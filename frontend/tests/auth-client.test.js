import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import axios, { AxiosError } from "axios";

const storage = new Map();
Object.defineProperty(globalThis, "localStorage", {
  configurable: true,
  value: {
    getItem: (key) => storage.get(key) ?? null,
    removeItem: (key) => storage.delete(key),
  },
});

let send;
const originalAdapter = axios.defaults.adapter;
axios.defaults.adapter = (config) => send(config);
const { getApiErrorMessage, getHistory, getMe, login, onSessionExpired, register, runSession } = await import("../src/api/client.js");
axios.defaults.adapter = originalAdapter;

function rejectWith(status, config) {
  return Promise.reject(new AxiosError("Request failed", undefined, config, undefined, { status }));
}

beforeEach(() => storage.set("token", "stored-test-token"));

test("study submission sends the caller's idempotency key with the bearer token", async () => {
  send = async (config) => {
    assert.equal(config.headers.get("Idempotency-Key"), "retryable-draft");
    assert.equal(config.headers.get("Authorization"), "Bearer stored-test-token");
    return { status: 201, data: { session_id: 1 }, config };
  };

  assert.equal((await runSession({}, "retryable-draft")).data.session_id, 1);
});

test("a protected 401 clears the token sent by that request and notifies the app once", async (t) => {
  const listener = t.mock.fn();
  t.after(onSessionExpired(listener));
  send = (config) => {
    assert.equal(config.headers.get("Authorization"), "Bearer stored-test-token");
    return rejectWith(401, config);
  };

  await assert.rejects(Promise.all([getMe(), getHistory()]));
  assert.equal(storage.has("token"), false);
  assert.equal(listener.mock.callCount(), 1);
});

test("a temporary profile outage preserves credentials for retry", async (t) => {
  const listener = t.mock.fn();
  t.after(onSessionExpired(listener));
  send = (config) => rejectWith(503, config);
  await assert.rejects(getMe());
  assert.equal(storage.get("token"), "stored-test-token");
  assert.equal(listener.mock.callCount(), 0);

  send = async (config) => ({ status: 200, data: { id: 1 }, config });
  assert.equal((await getMe()).data.id, 1);
});

test("a late unauthorized response cannot clear a newer session", async (t) => {
  const listener = t.mock.fn();
  t.after(onSessionExpired(listener));
  send = (config) => {
    assert.equal(config.headers.get("Authorization"), "Bearer stored-test-token");
    storage.set("token", "new-test-token");
    return rejectWith(401, config);
  };

  await assert.rejects(getHistory());
  assert.equal(storage.get("token"), "new-test-token");
  assert.equal(listener.mock.callCount(), 0);
});

test("login and registration do not attach or invalidate an existing token", async (t) => {
  const listener = t.mock.fn();
  t.after(onSessionExpired(listener));
  send = (config) => {
    assert.equal(config.headers.get("Authorization"), undefined);
    return rejectWith(401, config);
  };

  await assert.rejects(login({}));
  await assert.rejects(register({}));
  assert.equal(storage.get("token"), "stored-test-token");
  assert.equal(listener.mock.callCount(), 0);
});

test("auth forms receive a string for validation, API, and network errors", () => {
  const errorWith = (detail) => ({ response: { data: { detail } } });
  assert.equal(getApiErrorMessage(errorWith([{ msg: "Value error, Password is too long." }]), "Fallback"), "Password is too long.");
  assert.equal(getApiErrorMessage(errorWith("Incorrect email or password."), "Fallback"), "Incorrect email or password.");
  assert.equal(getApiErrorMessage(new Error("Network error"), "Fallback"), "Fallback");
});

test("a study validation error identifies the invalid field as readable text", () => {
  const detail = [{ loc: ["body", "hours_available"], msg: "Value error, Enter a decimal number of hours." }];
  const message = getApiErrorMessage(
    { response: { data: { detail } } },
    "Fallback",
    { hours_available: "Hours available" },
  );
  assert.equal(message, "Hours available — Enter a decimal number of hours.");
});

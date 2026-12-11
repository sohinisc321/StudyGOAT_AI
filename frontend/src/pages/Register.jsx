import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { getAuthErrorMessage, register } from "../api/client";
import { useAuth } from "../context/useAuth";

export default function Register() {
  const [form, setForm] = useState({ email: "", password: "", full_name: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const { loginUser } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    if (form.password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    setLoading(true);
    try {
      const res = await register(form);
      loginUser(res.data.access_token, {
        id: res.data.user_id,
        email: res.data.email,
        full_name: res.data.full_name,
      });
      navigate("/study");
    } catch (err) {
      setError(getAuthErrorMessage(err, "Registration failed. Try again."));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-stone-950 flex items-center justify-center px-6">
      <div className="w-full max-w-sm">
        <div className="text-center mb-8">
          <Link to="/" className="inline-flex items-center gap-2 mb-6">
            <span className="text-3xl">🐐</span>
            <span className="font-black text-amber-400 text-2xl tracking-tighter">StudyGOAT</span>
          </Link>
          <h1 className="text-2xl font-black text-stone-100">Create your account</h1>
          <p className="text-stone-500 text-sm mt-1">Free to use. No credit card needed.</p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {error && (
            <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-red-400 text-sm">
              {error}
            </div>
          )}

          <div>
            <label className="block text-xs font-bold text-stone-400 uppercase tracking-wider mb-1.5">
              Full name <span className="text-stone-600 normal-case font-normal">(optional)</span>
            </label>
            <input
              type="text"
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              className="w-full px-4 py-3 bg-stone-900 border border-stone-700 rounded-xl text-stone-100 text-sm focus:outline-none focus:border-amber-400 transition-colors placeholder:text-stone-600"
              placeholder="Your name"
            />
          </div>

          <div>
            <label className="block text-xs font-bold text-stone-400 uppercase tracking-wider mb-1.5">
              Email
            </label>
            <input
              type="email" required
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              className="w-full px-4 py-3 bg-stone-900 border border-stone-700 rounded-xl text-stone-100 text-sm focus:outline-none focus:border-amber-400 transition-colors placeholder:text-stone-600"
              placeholder="you@example.com"
            />
          </div>

          <div>
            <label className="block text-xs font-bold text-stone-400 uppercase tracking-wider mb-1.5">
              Password
            </label>
            <input
              type="password" required
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              className="w-full px-4 py-3 bg-stone-900 border border-stone-700 rounded-xl text-stone-100 text-sm focus:outline-none focus:border-amber-400 transition-colors placeholder:text-stone-600"
              placeholder="Min. 8 characters"
            />
          </div>

          <button
            type="submit" disabled={loading}
            className="w-full py-3 bg-amber-400 text-stone-950 rounded-xl font-black text-sm hover:bg-amber-300 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {loading ? "Creating account..." : "Create account →"}
          </button>
        </form>

        <p className="text-center text-stone-500 text-sm mt-6">
          Already have an account?{" "}
          <Link to="/login" className="text-amber-400 hover:text-amber-300 font-semibold">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}

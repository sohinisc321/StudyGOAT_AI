import { Link, useNavigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function Navbar() {
  const { user, logoutUser } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const handleLogout = () => {
    logoutUser();
    navigate("/");
  };

  const isActive = (path) => location.pathname === path;

  return (
    <nav className="border-b border-stone-800 bg-stone-950/80 backdrop-blur-sm sticky top-0 z-50">
      <div className="max-w-5xl mx-auto px-6 h-14 flex items-center justify-between">
        <Link to="/study" className="flex items-center gap-2 group">
          <span className="text-2xl">🐐</span>
          <span className="font-black text-amber-400 tracking-tighter text-lg">
            StudyGOAT
          </span>
        </Link>

        <div className="flex items-center gap-1">
          <Link
            to="/study"
            className={`px-4 py-1.5 rounded-lg text-sm font-medium transition-all ${
              isActive("/study")
                ? "bg-amber-400 text-stone-950"
                : "text-stone-400 hover:text-stone-100"
            }`}
          >
            Study
          </Link>
          <Link
            to="/history"
            className={`px-4 py-1.5 rounded-lg text-sm font-medium transition-all ${
              isActive("/history")
                ? "bg-amber-400 text-stone-950"
                : "text-stone-400 hover:text-stone-100"
            }`}
          >
            History
          </Link>
          <div className="w-px h-5 bg-stone-700 mx-2" />
          <span className="text-stone-500 text-sm hidden sm:block">
            {user?.full_name || user?.email}
          </span>
          <button
            onClick={handleLogout}
            className="ml-3 px-3 py-1.5 text-sm text-stone-400 hover:text-red-400 transition-colors"
          >
            Logout
          </button>
        </div>
      </div>
    </nav>
  );
}

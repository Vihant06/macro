import React, { useRef } from 'react';
import { BrowserRouter as Router, Routes, Route, Link, useLocation, Navigate, useNavigate } from 'react-router-dom';
import Dashboard from './pages/Dashboard';
import Food from './pages/Food';
import Workout from './pages/Workout';
import WorkoutSession from './components/WorkoutSession';
import Progress from './pages/Progress';
import Profile from './pages/Profile';
import AICoach from './pages/AICoach';
import Login from './pages/Login';
import Signup from './pages/Signup';
import { PublicHome, PrivacyPolicy } from './pages/PublicPages';
import { AuthProvider, useAuth } from './context/AuthContext';
import { DateProvider, useDate } from './context/DateContext';
import { ErrorBoundary } from './components/ErrorBoundary';

function TopAppBar() {
  const { user } = useAuth();
  const { selectedDate, setSelectedDate } = useDate();
  const dateInputRef = useRef(null);
  const initial = user?.name?.charAt(0)?.toUpperCase() || 'U';

  const isToday = () => {
    const today = new Date().toISOString().split('T')[0];
    return selectedDate === today;
  };

  const displayDate = () => {
    if (isToday()) return 'Today';
    const [y, m, d] = (selectedDate || '').split('-').map(Number);
    if (!y || !m || !d) return 'Today';
    const date = new Date(y, m - 1, d);
    return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  };

  const openCalendar = () => {
    if (dateInputRef.current) {
      if (typeof dateInputRef.current.showPicker === 'function') {
        try {
          dateInputRef.current.showPicker();
        } catch {
          dateInputRef.current.focus();
        }
      } else {
        dateInputRef.current.focus();
      }
    }
  };

  const changeDay = (offset) => {
    const [y, m, d] = (selectedDate || new Date().toISOString().split('T')[0]).split('-').map(Number);
    const date = new Date(y, m - 1, d + offset);
    const yyyy = date.getFullYear();
    const mm = String(date.getMonth() + 1).padStart(2, '0');
    const dd = String(date.getDate()).padStart(2, '0');
    setSelectedDate(`${yyyy}-${mm}-${dd}`);
  };

  const resetToToday = (e) => {
    e.stopPropagation();
    const today = new Date().toISOString().split('T')[0];
    setSelectedDate(today);
  };

  return (
    <header style={{
      position: 'fixed', top: 0, width: '100%', zIndex: 50,
      background: 'rgba(255, 255, 255, 0.7)',
      backdropFilter: 'blur(24px)',
      WebkitBackdropFilter: 'blur(24px)',
      display: 'flex', justifyContent: 'space-between', alignItems: 'center',
      padding: '1rem 1.5rem',
      borderBottom: '1px solid rgba(255, 255, 255, 0.4)'
    }}>
      <div className="flex items-center gap-3">
        <div style={{
          width: '40px', height: '40px', borderRadius: '50%',
          background: 'linear-gradient(135deg, var(--primary), var(--primary-container))',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          border: '2px solid rgba(183,16,42,0.1)'
        }}>
          <span style={{ color: 'white', fontWeight: 700, fontSize: '1rem' }}>{initial}</span>
        </div>
        <div className="flex flex-col">
          <span style={{ fontSize: '10px', textTransform: 'uppercase', letterSpacing: '0.1em', color: '#71717a', fontWeight: 500 }}>
            Precision Tracking
          </span>
          <h1 className="font-manrope text-xl font-bold" style={{ color: 'var(--primary)', letterSpacing: '-0.05em' }}>
            Macros
          </h1>
        </div>
      </div>
      
      {/* Calendar Controls with Native Picker & Quick Nav */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', position: 'relative' }}>
        <button
          onClick={() => changeDay(-1)}
          title="Previous day"
          aria-label="Previous day"
          style={{
            width: '32px', height: '32px', borderRadius: '50%',
            border: 'none', background: 'rgba(0,0,0,0.04)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            cursor: 'pointer', color: '#71717a', padding: 0
          }}
        >
          <span className="material-symbols-outlined" style={{ fontSize: '18px' }}>chevron_left</span>
        </button>

        <button 
          onClick={openCalendar}
          className="glass-card" 
          title="Click to choose a date"
          style={{
            height: '36px', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.4rem',
            borderRadius: '9999px', border: '1px solid rgba(0,0,0,0.06)', cursor: 'pointer', padding: '0 0.85rem', 
            background: !isToday() ? 'rgba(225, 29, 72, 0.1)' : 'rgba(255, 255, 255, 0.85)',
            boxShadow: '0 2px 8px rgba(0,0,0,0.04)'
          }}
        >
          <span className="font-inter font-semibold" style={{ fontSize: '0.78rem', color: !isToday() ? 'var(--primary)' : '#3f3f46' }}>
            {displayDate()}
          </span>
          <span className="material-symbols-outlined text-primary" style={{ fontSize: '1.15rem' }}>calendar_today</span>
        </button>

        <button
          onClick={() => changeDay(1)}
          title="Next day"
          aria-label="Next day"
          style={{
            width: '32px', height: '32px', borderRadius: '50%',
            border: 'none', background: 'rgba(0,0,0,0.04)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            cursor: 'pointer', color: '#71717a', padding: 0
          }}
        >
          <span className="material-symbols-outlined" style={{ fontSize: '18px' }}>chevron_right</span>
        </button>

        {!isToday() && (
          <button
            onClick={resetToToday}
            className="font-inter font-semibold"
            title="Reset to today"
            style={{
              padding: '0.2rem 0.6rem', borderRadius: '9999px', fontSize: '0.7rem',
              background: 'var(--primary)', color: 'white', border: 'none', cursor: 'pointer',
              marginLeft: '0.2rem'
            }}
          >
            Today
          </button>
        )}

        <input 
          ref={dateInputRef}
          type="date"
          value={selectedDate}
          onChange={(e) => {
            if (e.target.value) setSelectedDate(e.target.value);
          }}
          style={{
            position: 'absolute',
            bottom: 0,
            right: 0,
            width: '1px',
            height: '1px',
            opacity: 0,
            pointerEvents: 'none'
          }}
        />
      </div>
    </header>
  );
}

function BottomNavBar() {
  const location = useLocation();

  const navItems = [
    { path: '/', label: 'Dashboard', icon: 'grid_view' },
    { path: '/food', label: 'Food', icon: 'restaurant' },
    { path: '/workout', label: 'Workout', icon: 'fitness_center' },
    { path: '/coach', label: 'Coach', icon: 'psychology' },
    { path: '/profile', label: 'Profile', icon: 'person' },
  ];

  return (
    <nav style={{
      position: 'fixed', bottom: 0, left: 0, width: '100%',
      display: 'flex', justifyContent: 'space-around', alignItems: 'center',
      padding: '0.5rem 1rem 1.5rem 1rem',
      background: 'rgba(255, 255, 255, 0.8)',
      backdropFilter: 'blur(32px)',
      WebkitBackdropFilter: 'blur(32px)',
      borderRadius: '1.5rem 1.5rem 0 0',
      zIndex: 50,
      boxShadow: '0px -10px 40px rgba(65,0,7,0.06)',
      borderTop: '1px solid rgba(255, 255, 255, 0.4)'
    }}>
      {navItems.map((item) => {
        const isActive = location.pathname === item.path;
        return (
          <Link key={item.path} to={item.path} style={{
            display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
            textDecoration: 'none',
            padding: '0.375rem 1rem',
            borderRadius: '9999px',
            background: isActive ? 'rgba(225, 29, 72, 0.1)' : 'transparent',
            color: isActive ? 'var(--primary)' : '#a1a1aa',
            transition: 'all 0.2s ease-in-out'
          }}>
            <span className="material-symbols-outlined" style={{ fontVariationSettings: isActive ? "'FILL' 1" : "'FILL' 0" }}>
              {item.icon}
            </span>
            <span className="font-inter font-medium" style={{ fontSize: '10px', textTransform: 'uppercase', marginTop: '4px', letterSpacing: '0.025em' }}>
              {item.label}
            </span>
          </Link>
        );
      })}
    </nav>
  );
}

function FAB() {
  const navigate = useNavigate();
  const location = useLocation();
  // Hide FAB on the AI Coach page since it has its own input bar
  if (location.pathname === '/coach') return null;
  return (
    <button onClick={() => navigate('/food')} style={{
      position: 'fixed', bottom: '7rem', right: '1.5rem',
      width: '3.5rem', height: '3.5rem',
      background: 'var(--primary)', color: 'var(--on-primary)',
      borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center',
      boxShadow: '0 10px 25px rgba(183, 16, 42, 0.4)',
      border: 'none', cursor: 'pointer', zIndex: 40,
      transition: 'transform 0.2s ease'
    }}>
      <span className="material-symbols-outlined" style={{ fontSize: '1.5rem' }}>add</span>
    </button>
  );
}

function PrivateRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <div>Loading...</div>;
  return user ? children : <Navigate to="/login" />;
}

function AppRoutes() {
  const { user, loading } = useAuth();
  const { pathname } = useLocation();
  const showChrome = user && !['/home', '/privacy'].includes(pathname);
  return (
    <ErrorBoundary>
      <div className={showChrome && pathname === "/coach" ? "coach-page" : undefined}>
      {showChrome && <TopAppBar />}
      <div className={showChrome ? `app-container${pathname === '/coach' ? ' app-container--coach' : ''}` : undefined}>
        <Routes>
          <Route path="/login" element={user ? <Navigate to="/" /> : <Login />} />
          <Route path="/signup" element={user ? <Navigate to="/" /> : <Signup />} />
          <Route path="/" element={loading ? <div role="status">Loading Macros…</div> : user ? <Dashboard /> : <PublicHome />} />
          <Route path="/home" element={<PublicHome />} />
          <Route path="/privacy" element={<PrivacyPolicy />} />
          <Route path="/food" element={<PrivateRoute><Food /></PrivateRoute>} />
          <Route path="/workout" element={<PrivateRoute><Workout /></PrivateRoute>} />
          <Route path="/workout/session" element={<PrivateRoute><WorkoutSession /></PrivateRoute>} />
          <Route path="/progress" element={<PrivateRoute><Progress /></PrivateRoute>} />
          <Route path="/coach" element={<PrivateRoute><AICoach /></PrivateRoute>} />
          <Route path="/profile" element={<PrivateRoute><div style={{ paddingBottom: '2rem' }}><Profile /></div></PrivateRoute>} />
        </Routes>
      </div>
      {showChrome && <FAB />}
      {showChrome && <BottomNavBar />}
      </div>
    </ErrorBoundary>
  );
}

function App() {
  return (
    <AuthProvider>
      <DateProvider>
        <Router><AppRoutes /></Router>
      </DateProvider>
    </AuthProvider>
  );
}

export default App;

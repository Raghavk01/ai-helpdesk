import React, { useEffect, useState } from 'react';
import { ShieldCheck, GraduationCap, ArrowRight } from 'lucide-react';
import { PortalUser } from '../types';

interface AuthViewProps {
  variant: 'student' | 'admin';
  needsAdminSetup: boolean;
  notice?: string | null;
  onAuthSuccess: (user: PortalUser, token: string) => void;
  onAdminClaimed: () => void;
  onSwitchVariant: (target: 'student' | 'admin') => void;
}

const CLAN_OPTIONS = ['Air Falcons', 'Wild Cats', 'Forest Rhinos', 'Water Sharks'];

export const AuthView: React.FC<AuthViewProps> = ({
  variant,
  needsAdminSetup,
  notice,
  onAuthSuccess,
  onAdminClaimed,
  onSwitchVariant,
}) => {
  const isAdminPage = variant === 'admin';
  const [mode, setMode] = useState<'login' | 'register' | 'setup'>(() =>
    isAdminPage && needsAdminSetup ? 'setup' : 'login'
  );
  const [username, setUsername] = useState(() => (isAdminPage && needsAdminSetup ? 'admin' : ''));
  const [fullName, setFullName] = useState(() =>
    isAdminPage && needsAdminSetup ? 'DSW Portal Administrator' : ''
  );
  const [studentId, setStudentId] = useState('');
  const [email, setEmail] = useState('');
  const [clan, setClan] = useState('Wild Cats');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Reset form mode cleanly whenever switching between Student Login and Admin Login pages
  useEffect(() => {
    setError(null);
    setPassword('');
    setConfirmPassword('');
    if (isAdminPage) {
      setMode(needsAdminSetup ? 'setup' : 'login');
      setUsername(needsAdminSetup ? 'admin' : '');
      setFullName(needsAdminSetup ? 'DSW Portal Administrator' : '');
    } else {
      setMode('login');
      setUsername('');
      setFullName('');
    }
  }, [isAdminPage, needsAdminSetup]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (mode === 'setup' && password !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }

    setBusy(true);
    try {
      const endpoint =
        mode === 'setup'
          ? '/api/auth/setup-admin'
          : mode === 'register'
          ? '/api/auth/register'
          : '/api/auth/login';

      const body =
        mode === 'setup'
          ? { username: username.trim() || 'admin', fullName: fullName.trim() || 'DSW Portal Administrator', password }
          : mode === 'register'
          ? { username, fullName, studentId, email, clan, password }
          : { username, password, expectedRole: isAdminPage ? 'admin' : 'student' };

      const resp = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await resp.json();
      if (!resp.ok) {
        setError(data?.error || 'Authentication failed.');
        return;
      }
      if (mode === 'setup') onAdminClaimed();
      onAuthSuccess(data.user as PortalUser, data.token as string);
    } catch {
      setError('Unable to reach authentication server. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  if (isAdminPage) {
    return (
      <div className="max-w-lg mx-auto px-6 py-14 w-full">
        <div className="bg-white border-2 border-[#1a1a1a] shadow-sm overflow-hidden">
          {/* Dedicated Dark Institutional Admin Header */}
          <div className="bg-[#111111] text-white px-8 py-6 border-b-4 border-[#c43a3a]">
            <div className="flex items-center gap-2 font-mono text-[0.65rem] uppercase tracking-[0.16em] text-[#f87171] font-bold mb-1.5">
              <ShieldCheck className="w-4 h-4" />
              <span>
                {mode === 'setup' ? 'One-Time First-Run Setup' : 'Restricted Administrator Access'}
              </span>
            </div>
            <h1 className="font-serif-cormorant text-3xl sm:text-4xl font-semibold leading-tight">
              {mode === 'setup' ? 'Create DSW Admin Account' : 'DSW Admin Login'}
            </h1>
            <p className="text-[0.8rem] text-white/70 mt-1.5">
              {mode === 'setup'
                ? 'No administrator account exists yet. Set your Admin username and password below—this setup form locks once claimed.'
                : 'Sign in with your DSW Administrator credentials to unlock the Admin Portal, analytics, event approvals, and official MRU sync.'}
            </p>
          </div>

          <div className="p-8">
            {notice && (
              <div className="mb-4 px-3.5 py-2.5 border border-[rgba(21,128,61,0.35)] bg-[#f0fdf4] text-[#15803d] font-mono text-[0.72rem]">
                {notice}
              </div>
            )}

            {mode === 'login' && needsAdminSetup && (
              <div className="mb-4 px-3.5 py-2.5 border border-[rgba(153,27,27,0.35)] bg-[#fdf2f2] text-[#991b1b] font-mono text-[0.72rem]">
                <strong>No Admin account yet.</strong> Student accounts cannot access Admin.{' '}
                <button
                  type="button"
                  onClick={() => {
                    setMode('setup');
                    setUsername('admin');
                    setFullName('DSW Portal Administrator');
                    setError(null);
                  }}
                  className="underline font-bold cursor-pointer"
                >
                  Create Admin Account →
                </button>
              </div>
            )}

            {error && (
              <div className="mb-4 px-3.5 py-2.5 border border-[rgba(153,27,27,0.35)] bg-[#fdf2f2] text-[#991b1b] font-mono text-[0.72rem]">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block font-mono text-[0.65rem] uppercase tracking-[0.1em] text-[rgba(26,26,26,0.65)] font-bold mb-1">
                  Admin Username
                </label>
                <input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="admin"
                  minLength={3}
                  required
                  className="w-full px-3 py-2.5 border border-[rgba(26,26,26,0.28)] text-sm focus:outline-none focus:border-[#1a1a1a]"
                />
              </div>

              {mode === 'setup' && (
                <div>
                  <label className="block font-mono text-[0.65rem] uppercase tracking-[0.1em] text-[rgba(26,26,26,0.65)] font-bold mb-1">
                    Administrator Display Name
                  </label>
                  <input
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="DSW Portal Administrator"
                    required
                    className="w-full px-3 py-2.5 border border-[rgba(26,26,26,0.28)] text-sm focus:outline-none focus:border-[#1a1a1a]"
                  />
                </div>
              )}

              <div>
                <label className="block font-mono text-[0.65rem] uppercase tracking-[0.1em] text-[rgba(26,26,26,0.65)] font-bold mb-1">
                  Password {mode === 'setup' ? '(min 8 characters)' : ''}
                </label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  minLength={mode === 'setup' ? 8 : 1}
                  required
                  className="w-full px-3 py-2.5 border border-[rgba(26,26,26,0.28)] text-sm focus:outline-none focus:border-[#1a1a1a]"
                />
              </div>

              {mode === 'setup' && (
                <div>
                  <label className="block font-mono text-[0.65rem] uppercase tracking-[0.1em] text-[rgba(26,26,26,0.65)] font-bold mb-1">
                    Confirm Admin Password
                  </label>
                  <input
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    minLength={8}
                    required
                    className="w-full px-3 py-2.5 border border-[rgba(26,26,26,0.28)] text-sm focus:outline-none focus:border-[#1a1a1a]"
                  />
                </div>
              )}

              <button
                type="submit"
                disabled={busy}
                className="w-full py-2.5 bg-[#c43a3a] hover:bg-[#991b1b] text-white font-mono text-[0.72rem] uppercase tracking-[0.1em] transition-colors cursor-pointer disabled:opacity-60"
              >
                {busy
                  ? 'Please wait...'
                  : mode === 'setup'
                  ? 'Create Admin Account & Open Portal'
                  : 'Sign In to Admin Portal'}
              </button>
            </form>

            <div className="mt-5 pt-4 border-t border-[rgba(26,26,26,0.1)] flex flex-wrap justify-between items-center gap-2 text-[0.76rem] text-[rgba(26,26,26,0.62)]">
              {mode === 'setup' ? (
                <button
                  type="button"
                  onClick={() => { setMode('login'); setError(null); }}
                  className="font-mono text-[0.66rem] uppercase tracking-[0.06em] hover:text-[#1a1a1a] cursor-pointer"
                >
                  ← Already configured? Admin Sign In
                </button>
              ) : (
                <span>Looking for student tools?</span>
              )}
              <button
                type="button"
                onClick={() => onSwitchVariant('student')}
                className="inline-flex items-center gap-1 font-mono text-[0.66rem] uppercase tracking-[0.06em] text-[#1a1a1a] hover:text-[#c43a3a] font-bold cursor-pointer"
              >
                <span>Student Login</span>
                <ArrowRight className="w-3 h-3" />
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // Dedicated Student Login & Registration Page
  return (
    <div className="max-w-lg mx-auto px-6 py-14 w-full">
      <div className="bg-white border border-[#1a1a1a] p-8 sm:p-9">
        <div className="flex items-center gap-2 font-mono text-[0.65rem] uppercase tracking-[0.16em] text-[#c43a3a] font-bold mb-1">
          <GraduationCap className="w-4 h-4" />
          <span>{mode === 'register' ? 'New Student Account' : 'MRU Student Portal'}</span>
        </div>
        <h1 className="font-serif-cormorant text-4xl font-semibold text-[#1a1a1a] mt-1 mb-2 leading-tight">
          {mode === 'register' ? 'Create Student Account' : 'Student Sign In'}
        </h1>
        <p className="text-[0.82rem] text-[rgba(26,26,26,0.62)] mb-5">
          {mode === 'register'
            ? 'Register as a Manav Rachna student to pre-fill event E-Passes, track grievances, and earn Clan points.'
            : 'Sign in with your student account to register for events, download E-Passes, and track campus updates.'}
        </p>

        {notice && (
          <div className="mb-4 px-3.5 py-2.5 border border-[rgba(21,128,61,0.35)] bg-[#f0fdf4] text-[#15803d] font-mono text-[0.72rem]">
            {notice}
          </div>
        )}

        {error && (
          <div className="mb-4 px-3.5 py-2.5 border border-[rgba(153,27,27,0.35)] bg-[#fdf2f2] text-[#991b1b] font-mono text-[0.72rem]">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block font-mono text-[0.65rem] uppercase tracking-[0.1em] text-[rgba(26,26,26,0.6)] font-bold mb-1">
              Student Username
            </label>
            <input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="e.g., aarav.mru"
              minLength={3}
              required
              className="w-full px-3 py-2.5 border border-[rgba(26,26,26,0.22)] text-sm focus:outline-none focus:border-[#1a1a1a]"
            />
          </div>

          {mode === 'register' && (
            <>
              <div>
                <label className="block font-mono text-[0.65rem] uppercase tracking-[0.1em] text-[rgba(26,26,26,0.6)] font-bold mb-1">
                  Full Name
                </label>
                <input
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g., Aarav Sharma"
                  required
                  className="w-full px-3 py-2.5 border border-[rgba(26,26,26,0.22)] text-sm focus:outline-none focus:border-[#1a1a1a]"
                />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-mono text-[0.65rem] uppercase tracking-[0.1em] text-[rgba(26,26,26,0.6)] font-bold mb-1">
                    Roll Number
                  </label>
                  <input
                    value={studentId}
                    onChange={(e) => setStudentId(e.target.value)}
                    placeholder="2024MRUCS0881"
                    className="w-full px-3 py-2.5 border border-[rgba(26,26,26,0.22)] text-sm focus:outline-none focus:border-[#1a1a1a]"
                  />
                </div>
                <div>
                  <label className="block font-mono text-[0.65rem] uppercase tracking-[0.1em] text-[rgba(26,26,26,0.6)] font-bold mb-1">
                    Student Clan
                  </label>
                  <select
                    value={clan}
                    onChange={(e) => setClan(e.target.value)}
                    className="w-full px-3 py-2.5 border border-[rgba(26,26,26,0.22)] bg-white text-sm focus:outline-none focus:border-[#1a1a1a]"
                  >
                    {CLAN_OPTIONS.map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </select>
                </div>
              </div>
              <div>
                <label className="block font-mono text-[0.65rem] uppercase tracking-[0.1em] text-[rgba(26,26,26,0.6)] font-bold mb-1">
                  MRU Email
                </label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="student@mru.edu.in"
                  className="w-full px-3 py-2.5 border border-[rgba(26,26,26,0.22)] text-sm focus:outline-none focus:border-[#1a1a1a]"
                />
              </div>
            </>
          )}

          <div>
            <label className="block font-mono text-[0.65rem] uppercase tracking-[0.1em] text-[rgba(26,26,26,0.6)] font-bold mb-1">
              Password
            </label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              minLength={6}
              required
              className="w-full px-3 py-2.5 border border-[rgba(26,26,26,0.22)] text-sm focus:outline-none focus:border-[#1a1a1a]"
            />
          </div>

          <button
            type="submit"
            disabled={busy}
            className="w-full py-2.5 bg-[#1a1a1a] hover:bg-black text-white font-mono text-[0.72rem] uppercase tracking-[0.1em] transition-colors cursor-pointer disabled:opacity-60"
          >
            {busy
              ? 'Please wait...'
              : mode === 'register'
              ? 'Create Student Account'
              : 'Sign In as Student'}
          </button>
        </form>

        <div className="mt-5 pt-4 border-t border-[rgba(26,26,26,0.09)] flex justify-between items-center text-[0.78rem] text-[rgba(26,26,26,0.6)]">
          {mode === 'login' ? (
            <>
              <span>New student?</span>
              <button
                type="button"
                onClick={() => { setMode('register'); setError(null); }}
                className="border border-[#1a1a1a] px-3 py-1 font-mono text-[0.65rem] uppercase tracking-[0.08em] text-[#1a1a1a] hover:bg-[#1a1a1a] hover:text-white cursor-pointer"
              >
                Register Student →
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={() => { setMode('login'); setError(null); }}
              className="font-mono text-[0.68rem] uppercase tracking-[0.08em] hover:text-[#1a1a1a] cursor-pointer"
            >
              ← Back to Student Sign In
            </button>
          )}
        </div>

        <div className="mt-4 pt-3 border-t border-dashed border-[rgba(26,26,26,0.12)] text-center">
          <button
            type="button"
            onClick={() => onSwitchVariant('admin')}
            className="font-mono text-[0.66rem] uppercase tracking-[0.06em] text-[rgba(26,26,26,0.55)] hover:text-[#c43a3a] cursor-pointer"
          >
            University Staff or DSW Administrator? Go to Admin Login →
          </button>
        </div>
      </div>
    </div>
  );
};

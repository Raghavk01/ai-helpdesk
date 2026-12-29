import React from 'react';
import { LogOut, ShieldCheck } from 'lucide-react';
import { PortalUser } from '../types';

export type NavTab = 'home' | 'events' | 'ai-desk' | 'tickets' | 'kb' | 'gpa' | 'map' | 'directory' | 'admin' | 'login' | 'admin-login';

interface NavbarProps {
  activeTab: NavTab;
  setActiveTab: (tab: NavTab) => void;
  openEmergencyModal: () => void;
  openNewTicketModal: () => void;
  currentUser: PortalUser | null;
  onLogout: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  activeTab,
  setActiveTab,
  openEmergencyModal,
  currentUser,
  onLogout,
}) => {
  return (
    <>
      {/* Top Notice */}
      <div className="bg-[#111111] text-[#ffffff] text-[0.7rem] py-2.5 px-6 sm:px-10 text-center tracking-[0.05em]">
        Manav Rachna University, Faridabad • Central Library Block H Open 24/7 • Admissions & Helpdesk Block A
      </div>

      {/* Editorial Header */}
      <header className="px-6 sm:px-10 py-6 sm:py-7 flex flex-col md:flex-row md:items-end justify-between gap-5 border-b border-[rgba(26,26,26,0.08)] bg-[#fdfcf9]">
        <div
          onClick={() => setActiveTab('home')}
          className="font-serif-cormorant text-3xl sm:text-[2.2rem] font-semibold leading-none tracking-[-0.02em] text-[#1a1a1a] cursor-pointer"
        >
          Manav Rachna University
        </div>

        <nav className="flex items-center gap-4 sm:gap-6 overflow-x-auto no-scrollbar">
          <button
            onClick={() => setActiveTab('home')}
            className={`text-[0.8rem] font-medium transition-colors cursor-pointer whitespace-nowrap bg-transparent border-none ${
              activeTab === 'home'
                ? 'text-[#c43a3a] font-bold underline underline-offset-4 decoration-2'
                : 'text-[rgba(26,26,26,0.55)] hover:text-[#1a1a1a]'
            }`}
          >
            Home & Gallery
          </button>
          <button
            onClick={() => setActiveTab('events')}
            className={`text-[0.8rem] font-medium transition-colors cursor-pointer whitespace-nowrap bg-transparent border-none ${
              activeTab === 'events'
                ? 'text-[#c43a3a] font-bold underline underline-offset-4 decoration-2'
                : 'text-[rgba(26,26,26,0.55)] hover:text-[#1a1a1a]'
            }`}
          >
            Campus Events (Blocks A-S)
          </button>
          <button
            onClick={() => setActiveTab('tickets')}
            className={`text-[0.8rem] font-medium transition-colors cursor-pointer whitespace-nowrap bg-transparent border-none ${
              activeTab === 'tickets'
                ? 'text-[#1a1a1a] font-semibold underline underline-offset-4 decoration-1'
                : 'text-[rgba(26,26,26,0.55)] hover:text-[#1a1a1a]'
            }`}
          >
            Grievances & Tickets
          </button>
          <button
            onClick={() => setActiveTab('ai-desk')}
            className={`text-[0.8rem] font-medium transition-colors cursor-pointer whitespace-nowrap bg-transparent border-none ${
              activeTab === 'ai-desk'
                ? 'text-[#1a1a1a] font-semibold underline underline-offset-4 decoration-1'
                : 'text-[rgba(26,26,26,0.55)] hover:text-[#1a1a1a]'
            }`}
          >
            AI Assistant
          </button>
          <button
            onClick={() => setActiveTab('map')}
            className={`text-[0.8rem] font-medium transition-colors cursor-pointer whitespace-nowrap bg-transparent border-none ${
              activeTab === 'map'
                ? 'text-[#1a1a1a] font-semibold underline underline-offset-4 decoration-1'
                : 'text-[rgba(26,26,26,0.55)] hover:text-[#1a1a1a]'
            }`}
          >
            Blocks Map (A-S)
          </button>
          <button
            onClick={() => setActiveTab('kb')}
            className={`text-[0.8rem] font-medium transition-colors cursor-pointer whitespace-nowrap bg-transparent border-none ${
              activeTab === 'kb'
                ? 'text-[#1a1a1a] font-semibold underline underline-offset-4 decoration-1'
                : 'text-[rgba(26,26,26,0.55)] hover:text-[#1a1a1a]'
            }`}
          >
            Knowledge
          </button>
          <button
            onClick={() => setActiveTab('gpa')}
            className={`text-[0.8rem] font-medium transition-colors cursor-pointer whitespace-nowrap bg-transparent border-none ${
              activeTab === 'gpa'
                ? 'text-[#1a1a1a] font-semibold underline underline-offset-4 decoration-1'
                : 'text-[rgba(26,26,26,0.55)] hover:text-[#1a1a1a]'
            }`}
          >
            GPA Tool
          </button>
          <button
            onClick={() => setActiveTab('directory')}
            className={`text-[0.8rem] font-medium transition-colors cursor-pointer whitespace-nowrap bg-transparent border-none ${
              activeTab === 'directory'
                ? 'text-[#1a1a1a] font-semibold underline underline-offset-4 decoration-1'
                : 'text-[rgba(26,26,26,0.55)] hover:text-[#1a1a1a]'
            }`}
          >
            Directory
          </button>
          {currentUser?.role === 'admin' && (
            <button
              onClick={() => setActiveTab('admin')}
              className={`inline-flex items-center gap-1 text-[0.8rem] font-medium transition-colors cursor-pointer whitespace-nowrap bg-transparent border-none ${
                activeTab === 'admin'
                  ? 'text-[#c43a3a] font-bold underline underline-offset-4 decoration-2'
                  : 'text-[#c43a3a]/85 hover:text-[#c43a3a]'
              }`}
            >
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>Admin</span>
            </button>
          )}
          <button
            onClick={openEmergencyModal}
            className="text-[0.8rem] font-semibold text-[#c43a3a] hover:underline cursor-pointer whitespace-nowrap"
          >
            SOS
          </button>
          {currentUser ? (
            <button
              onClick={onLogout}
              title="Log out and return to login page"
              aria-label="Log out"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-[#1a1a1a] font-mono text-[0.66rem] uppercase tracking-[0.06em] text-[#1a1a1a] hover:bg-[#1a1a1a] hover:text-white transition-colors cursor-pointer whitespace-nowrap"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Log Out ({currentUser.username})</span>
            </button>
          ) : (
            <button
              onClick={() => setActiveTab('login')}
              className={`px-3 py-1.5 border font-mono text-[0.66rem] uppercase tracking-[0.06em] transition-colors cursor-pointer whitespace-nowrap ${
                activeTab === 'login'
                  ? 'bg-[#1a1a1a] text-white border-[#1a1a1a]'
                  : 'border-[#1a1a1a] text-[#1a1a1a] hover:bg-[#1a1a1a] hover:text-white'
              }`}
            >
              Student Login
            </button>
          )}
        </nav>
      </header>
    </>
  );
};

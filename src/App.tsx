import { useState, useEffect } from 'react';
import { Navbar, NavTab } from './components/Navbar';
import { HomePage } from './components/HomePage';
import { EventsSection } from './components/EventsSection';
import { AIDesk } from './components/AIDesk';
import { TicketCenter } from './components/TicketCenter';
import { KnowledgeBase } from './components/KnowledgeBase';
import { GpaCalculator } from './components/GpaCalculator';
import { CampusMap } from './components/CampusMap';
import { Directory } from './components/Directory';
import { EmergencyModal } from './components/EmergencyModal';
import { AuthView } from './components/AuthView';
import { AdminPortal } from './components/AdminPortal';
import { INITIAL_TICKETS, INITIAL_EVENTS, CAMPUS_CLANS } from './data/mockData';
import {
  Ticket,
  TicketStatus,
  TicketUpdate,
  CampusEvent,
  PortalUser,
  EventRsvp,
  SyncStatus,
  ClanPointEntry,
} from './types';

export default function App() {
  const [activeTab, setActiveTab] = useState<NavTab>(() => {
    const hash = typeof window !== 'undefined' ? window.location.hash.toLowerCase() : '';
    if (hash === '#admin-login') return 'admin-login';
    if (hash === '#login') return 'login';
    return 'home';
  }); // Welcoming Home page with authentic photos!
  const [isEmergencyModalOpen, setIsEmergencyModalOpen] = useState(false);
  const [isCreateTicketModalOpen, setIsCreateTicketModalOpen] = useState(false);
  const [ticketPrefill, setTicketPrefill] = useState('');

  // In-memory auth session state (never stored in localStorage/sessionStorage)
  const [currentUser, setCurrentUser] = useState<PortalUser | null>(null);
  const [authToken, setAuthToken] = useState<string | null>(null);
  const [needsAdminSetup, setNeedsAdminSetup] = useState<boolean>(false);
  const [authNotice, setAuthNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetch('/api/auth/status')
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (active && data && typeof data.needsAdminSetup === 'boolean') {
          setNeedsAdminSetup(data.needsAdminSetup);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  // Persist RSVP E-Passes in localStorage
  const [rsvps, setRsvps] = useState<EventRsvp[]>(() => {
    try {
      const saved = localStorage.getItem('mru_rsvps');
      if (saved) return JSON.parse(saved);
    } catch (e) {
      console.error('Error loading RSVPs from localStorage', e);
    }
    return [];
  });

  useEffect(() => {
    try {
      localStorage.setItem('mru_rsvps', JSON.stringify(rsvps));
    } catch (e) {
      console.error('Error saving RSVPs to localStorage', e);
    }
  }, [rsvps]);

  // Persist Clan bonus adjustments in localStorage
  const [clanBonus, setClanBonus] = useState<Record<string, number>>(() => {
    try {
      const saved = localStorage.getItem('mru_clan_bonus');
      if (saved) return JSON.parse(saved);
    } catch (e) {
      console.error('Error loading clan bonuses from localStorage', e);
    }
    return {};
  });

  useEffect(() => {
    try {
      localStorage.setItem('mru_clan_bonus', JSON.stringify(clanBonus));
    } catch (e) {
      console.error('Error saving clan bonuses to localStorage', e);
    }
  }, [clanBonus]);

  // Persist Clan audit log in localStorage
  const [clanLog, setClanLog] = useState<ClanPointEntry[]>(() => {
    try {
      const saved = localStorage.getItem('mru_clan_log');
      if (saved) return JSON.parse(saved);
    } catch (e) {
      console.error('Error loading clan log from localStorage', e);
    }
    return [];
  });

  useEffect(() => {
    try {
      localStorage.setItem('mru_clan_log', JSON.stringify(clanLog));
    } catch (e) {
      console.error('Error saving clan log to localStorage', e);
    }
  }, [clanLog]);

  // Persist last official MRU web sync status
  const [lastSync, setLastSync] = useState<SyncStatus | null>(() => {
    try {
      const saved = localStorage.getItem('mru_last_sync');
      if (saved) return JSON.parse(saved);
    } catch (e) {
      console.error('Error loading sync status from localStorage', e);
    }
    return null;
  });

  useEffect(() => {
    try {
      if (lastSync) {
        localStorage.setItem('mru_last_sync', JSON.stringify(lastSync));
      }
    } catch (e) {
      console.error('Error saving sync status to localStorage', e);
    }
  }, [lastSync]);

  const liveClans = CAMPUS_CLANS.map((c) => ({
    ...c,
    points: c.points + (clanBonus[c.name] || 0),
  })).sort((a, b) => b.points - a.points);

  // Persist tickets in localStorage
  const [tickets, setTickets] = useState<Ticket[]>(() => {
    try {
      const saved = localStorage.getItem('mru_tickets');
      if (saved) {
        return JSON.parse(saved);
      }
    } catch (e) {
      console.error('Error loading tickets from localStorage', e);
    }
    return INITIAL_TICKETS;
  });

  useEffect(() => {
    try {
      localStorage.setItem('mru_tickets', JSON.stringify(tickets));
    } catch (e) {
      console.error('Error saving tickets to localStorage', e);
    }
  }, [tickets]);

  // Persist events in localStorage
  const [events, setEvents] = useState<CampusEvent[]>(() => {
    try {
      const saved = localStorage.getItem('mru_events');
      if (saved) {
        return JSON.parse(saved);
      }
    } catch (e) {
      console.error('Error loading events from localStorage', e);
    }
    return INITIAL_EVENTS;
  });

  useEffect(() => {
    try {
      localStorage.setItem('mru_events', JSON.stringify(events));
    } catch (e) {
      console.error('Error saving events to localStorage', e);
    }
  }, [events]);

  const handleAddEvent = (newEvent: CampusEvent) => {
    setEvents((prev) => [newEvent, ...prev]);
  };

  const handleRsvpCreated = (rsvp: EventRsvp) => {
    setRsvps((prev) => [rsvp, ...prev]);
    setEvents((prev) =>
      prev.map((evt) =>
        evt.id === rsvp.eventId
          ? { ...evt, registeredCount: evt.registeredCount + 1 }
          : evt
      )
    );
  };

  const handleAuthSuccess = (user: PortalUser, token: string) => {
    setCurrentUser(user);
    setAuthToken(token);
    setAuthNotice(null);
    setActiveTab(user.role === 'admin' ? 'admin' : 'home');
  };

  const handleLogout = () => {
    const wasAdmin = currentUser?.role === 'admin';
    const tokenToRevoke = authToken;
    if (tokenToRevoke) {
      fetch('/api/auth/logout', {
        method: 'POST',
        headers: { Authorization: `Bearer ${tokenToRevoke}` },
      }).catch(() => {});
    }
    setCurrentUser(null);
    setAuthToken(null);
    setAuthNotice(
      wasAdmin
        ? 'You have been logged out of the Admin Portal.'
        : 'You have been logged out successfully.'
    );
    setActiveTab(wasAdmin ? 'admin-login' : 'login');
  };

  const handleApproveEvent = (eventId: string, decision: 'approved' | 'rejected') => {
    setEvents((prev) =>
      prev.map((evt) =>
        evt.id === eventId ? { ...evt, approvalStatus: decision } : evt
      )
    );
  };

  const handleAdjustClan = (clanName: string, delta: number, reason: string) => {
    if (!Number.isFinite(delta) || delta === 0) return;
    setClanBonus((prev) => ({
      ...prev,
      [clanName]: (prev[clanName] || 0) + delta,
    }));
    setClanLog((prev) => [
      {
        id: `CLN-${Date.now()}`,
        clanName,
        delta,
        reason: reason.trim() || 'Admin adjustment',
        awardedBy: currentUser?.username || 'admin',
        timestamp: new Date().toLocaleString(),
      },
      ...prev,
    ]);
  };

  const handleCheckInPass = (passCode: string) => {
    const normalized = passCode.trim().toUpperCase();
    const match = rsvps.find((r) => r.passCode.toUpperCase() === normalized);
    if (!match || match.checkedIn) return;
    const now = new Date().toISOString();
    setRsvps((prev) =>
      prev.map((r) =>
        r.passCode.toUpperCase() === normalized
          ? { ...r, checkedIn: true, checkedInAt: now }
          : r
      )
    );
    handleAdjustClan(
      match.clan,
      match.clanPoints,
      `E-Pass check-in (${match.passCode}) · ${match.eventTitle}`
    );
  };

  const handleSyncEvents = async () => {
    const headers: Record<string, string> = {};
    if (authToken) {
      headers.Authorization = `Bearer ${authToken}`;
    }
    try {
      const res = await fetch('/api/events/sync', {
        method: 'POST',
        headers,
      });
      const data = await res.json();
      const ranAt = new Date().toISOString();
      if (!res.ok) {
        setLastSync({
          status: 'error',
          eventsSeen: 0,
          eventsAdded: 0,
          message: data?.error || 'Official MRU sync failed.',
          ranAt,
        });
        return;
      }
      const discovered: CampusEvent[] = Array.isArray(data?.events) ? data.events : [];
      const existingIds = new Set(events.map((e) => e.id));
      const fresh = discovered.filter((d) => !existingIds.has(d.id));
      if (fresh.length > 0) {
        setEvents((prev) => {
          const currentIds = new Set(prev.map((e) => e.id));
          const uniqueFresh = fresh.filter((d) => !currentIds.has(d.id));
          return uniqueFresh.length > 0 ? [...uniqueFresh, ...prev] : prev;
        });
      }
      setLastSync({
        status: data?.status === 'error' ? 'error' : 'ok',
        eventsSeen: typeof data?.eventsSeen === 'number' ? data.eventsSeen : discovered.length,
        eventsAdded: typeof data?.eventsAdded === 'number' ? data.eventsAdded : fresh.length,
        message: data?.message || 'Checked official manavrachna.edu.in feed.',
        ranAt,
      });
    } catch {
      setLastSync({
        status: 'error',
        eventsSeen: 0,
        eventsAdded: 0,
        message: 'Could not reach the sync endpoint.',
        ranAt: new Date().toISOString(),
      });
    }
  };

  const handleAddTicket = (newTicket: Ticket) => {
    setTickets((prev) => [newTicket, ...prev]);
  };

  const handleUpdateTicketStatus = (ticketId: string, status: TicketStatus, note?: string) => {
    setTickets((prev) =>
      prev.map((t) => {
        if (t.id === ticketId) {
          const updates = [...t.updates];
          if (note) {
            updates.push({
              id: `u-${Date.now()}`,
              author: 'Dean of Student Welfare (Block J)',
              text: note,
              timestamp: new Date().toISOString(),
              isOfficial: true,
            });
          }
          return {
            ...t,
            status,
            updatedAt: new Date().toISOString(),
            updates,
          };
        }
        return t;
      })
    );
  };

  const handleAddTicketUpdate = (ticketId: string, update: Omit<TicketUpdate, 'id'>) => {
    setTickets((prev) =>
      prev.map((t) => {
        if (t.id === ticketId) {
          return {
            ...t,
            updatedAt: new Date().toISOString(),
            updates: [
              ...t.updates,
              {
                id: `u-${Date.now()}`,
                ...update,
              },
            ],
          };
        }
        return t;
      })
    );
  };

  const handleConvertChatToTicket = (text: string) => {
    setTicketPrefill(text);
    setActiveTab('tickets');
    setIsCreateTicketModalOpen(true);
  };

  const handleAskAIAboutFaq = (_question: string) => {
    setActiveTab('ai-desk');
  };

  return (
    <div className="min-h-screen bg-[#fdfcf9] text-[#1a1a1a] flex flex-col font-sans selection:bg-[#1a1a1a] selection:text-[#fdfcf9]">
      {/* Top Navbar */}
      <Navbar
        activeTab={activeTab}
        setActiveTab={(tab) => {
          if (tab === 'login') setAuthNotice(null);
          setActiveTab(tab);
        }}
        openEmergencyModal={() => setIsEmergencyModalOpen(true)}
        openNewTicketModal={() => {
          setTicketPrefill('');
          setIsCreateTicketModalOpen(true);
          setActiveTab('tickets');
        }}
        currentUser={currentUser}
        onLogout={handleLogout}
      />

      {/* Main Content Area */}
      <main className="flex-1 flex flex-col">
        {activeTab === 'home' && (
          <HomePage
            onNavigateTab={setActiveTab}
            openEmergencyModal={() => setIsEmergencyModalOpen(true)}
            clans={liveClans}
          />
        )}
        {activeTab === 'events' && (
          <EventsSection
            events={events}
            onAddEvent={handleAddEvent}
            currentUser={currentUser}
            lastSync={lastSync}
            onRsvpCreated={handleRsvpCreated}
          />
        )}
        {activeTab === 'tickets' && (
          <TicketCenter
            tickets={tickets}
            onAddTicket={handleAddTicket}
            onUpdateTicketStatus={handleUpdateTicketStatus}
            onAddTicketUpdate={handleAddTicketUpdate}
            isCreateModalOpen={isCreateTicketModalOpen}
            setIsCreateModalOpen={setIsCreateTicketModalOpen}
            openEmergencyModal={() => setIsEmergencyModalOpen(true)}
            prefillDescription={ticketPrefill}
            setPrefillDescription={setTicketPrefill}
          />
        )}
        {activeTab === 'ai-desk' && (
          <AIDesk onConvertChatToTicket={handleConvertChatToTicket} />
        )}
        {activeTab === 'map' && <CampusMap />}
        {activeTab === 'kb' && (
          <KnowledgeBase onAskAIAboutFaq={handleAskAIAboutFaq} />
        )}
        {activeTab === 'gpa' && <GpaCalculator />}
        {activeTab === 'directory' && <Directory />}
        {activeTab === 'login' && (
          <AuthView
            variant="student"
            needsAdminSetup={needsAdminSetup}
            notice={authNotice}
            onAuthSuccess={handleAuthSuccess}
            onAdminClaimed={() => setNeedsAdminSetup(false)}
            onSwitchVariant={(target) => {
              setAuthNotice(null);
              setActiveTab(target === 'admin' ? 'admin-login' : 'login');
            }}
          />
        )}
        {activeTab === 'admin-login' && (
          <AuthView
            variant="admin"
            needsAdminSetup={needsAdminSetup}
            notice={authNotice}
            onAuthSuccess={handleAuthSuccess}
            onAdminClaimed={() => setNeedsAdminSetup(false)}
            onSwitchVariant={(target) => {
              setAuthNotice(null);
              setActiveTab(target === 'admin' ? 'admin-login' : 'login');
            }}
          />
        )}
        {activeTab === 'admin' &&
          (currentUser?.role === 'admin' ? (
            <AdminPortal
              user={currentUser}
              events={events}
              tickets={tickets}
              clans={liveClans}
              rsvps={rsvps}
              clanLog={clanLog}
              lastSync={lastSync}
              onSyncEvents={handleSyncEvents}
              onApproveEvent={handleApproveEvent}
              onCheckInPass={handleCheckInPass}
              onUpdateTicketStatus={handleUpdateTicketStatus}
              onAdjustClan={handleAdjustClan}
              onLogout={handleLogout}
            />
          ) : (
            <AuthView
              variant="admin"
              needsAdminSetup={needsAdminSetup}
              notice={authNotice || 'Please sign in with a DSW Administrator account to access the Admin Portal.'}
              onAuthSuccess={handleAuthSuccess}
              onAdminClaimed={() => setNeedsAdminSetup(false)}
              onSwitchVariant={(target) => {
                setAuthNotice(null);
                setActiveTab(target === 'admin' ? 'admin-login' : 'login');
              }}
            />
          ))}
      </main>

      {/* Footer */}
      <footer className="px-6 sm:px-10 py-6 border-t border-[rgba(26,26,26,0.08)] flex flex-col sm:flex-row justify-between items-center gap-4 text-[0.7rem] text-[rgba(26,26,26,0.5)] bg-[#fdfcf9] mt-auto">
        <div>
          © {new Date().getFullYear()} Manav Rachna University • Sector 43, Aravalli Hills, Faridabad • NAAC 'A' Grade Accredited
        </div>
        <div className="flex items-center gap-6">
          <button
            onClick={() => setActiveTab('home')}
            className="hover:text-[#1a1a1a] transition-colors cursor-pointer"
          >
            Home & Gallery
          </button>
          <button
            onClick={() => setActiveTab('events')}
            className="hover:text-[#1a1a1a] transition-colors cursor-pointer"
          >
            Campus Events (A-S)
          </button>
          <button
            onClick={() => setActiveTab('kb')}
            className="hover:text-[#1a1a1a] transition-colors cursor-pointer"
          >
            Guidelines
          </button>
          <button
            onClick={() => setActiveTab('directory')}
            className="hover:text-[#1a1a1a] transition-colors cursor-pointer"
          >
            Directory
          </button>
          {!currentUser && (
            <button
              onClick={() => {
                setAuthNotice(null);
                setActiveTab('admin-login');
              }}
              className="hover:text-[#c43a3a] transition-colors cursor-pointer"
            >
              Admin Login
            </button>
          )}
          <button
            onClick={() => setIsEmergencyModalOpen(true)}
            className="text-[#c43a3a] font-semibold hover:underline cursor-pointer"
          >
            Emergency Control Room (Ext. 4111)
          </button>
        </div>
      </footer>

      {/* Emergency Modal */}
      <EmergencyModal
        isOpen={isEmergencyModalOpen}
        onClose={() => setIsEmergencyModalOpen(false)}
      />
    </div>
  );
}

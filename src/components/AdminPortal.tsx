import React, { useState } from 'react';
import { LogOut, RefreshCw, Download, CheckCircle2 } from 'lucide-react';
import {
  CampusEvent,
  ClanPointEntry,
  EventRsvp,
  PortalUser,
  SyncStatus,
  Ticket,
  TicketStatus,
} from '../types';

interface ClanWithPoints {
  id: string;
  name: string;
  points: number;
  textColor: string;
}

interface AdminPortalProps {
  user: PortalUser;
  events: CampusEvent[];
  tickets: Ticket[];
  clans: ClanWithPoints[];
  rsvps: EventRsvp[];
  clanLog: ClanPointEntry[];
  lastSync: SyncStatus | null;
  onSyncEvents: () => Promise<void>;
  onApproveEvent: (eventId: string, decision: 'approved' | 'rejected') => void;
  onCheckInPass: (passCode: string) => void;
  onUpdateTicketStatus: (ticketId: string, status: TicketStatus, note?: string) => void;
  onAdjustClan: (clanName: string, delta: number, reason: string) => void;
  onLogout: () => void;
}

const STATUS_COLORS: Record<TicketStatus, string> = {
  Open: '#c43a3a',
  'In Progress': '#a37d58',
  Escalated: '#991b1b',
  Resolved: '#15803d',
  Closed: '#475569',
};

const TICKET_STATUSES: TicketStatus[] = ['Open', 'In Progress', 'Escalated', 'Resolved', 'Closed'];

function csvSafeCell(value: unknown): string {
  const s = String(value ?? '');
  const escaped = s && ['=', '+', '-', '@', '\t', '\r'].includes(s[0]) ? `'${s}` : s;
  return `"${escaped.replace(/"/g, '""')}"`;
}

function downloadCsv(filename: string, headers: string[], rows: unknown[][]) {
  const csv = [headers.map(csvSafeCell).join(','), ...rows.map((r) => r.map(csvSafeCell).join(','))].join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

const HorizontalBarChart: React.FC<{ items: { label: string; value: number; color: string }[] }> = ({ items }) => {
  const maxVal = Math.max(1, ...items.map((i) => i.value));
  return (
    <div className="space-y-2.5 mt-2">
      {items.length === 0 ? (
        <div className="font-mono text-[0.7rem] text-[rgba(26,26,26,0.5)]">No records yet</div>
      ) : (
        items.map((item) => (
          <div key={item.label} className="grid grid-cols-[130px_1fr_48px] items-center gap-3 font-mono text-[0.68rem]">
            <span className="truncate text-[#1a1a1a]">{item.label}</span>
            <div className="h-4 bg-[#f2efe8] overflow-hidden">
              <div
                className="h-full transition-all"
                style={{
                  width: `${Math.max(item.value > 0 ? 2 : 0, (item.value / maxVal) * 100)}%`,
                  backgroundColor: item.color,
                }}
              />
            </div>
            <span className="text-right font-bold text-[#1a1a1a]">{item.value.toLocaleString()}</span>
          </div>
        ))
      )}
    </div>
  );
};

export const AdminPortal: React.FC<AdminPortalProps> = ({
  user,
  events,
  tickets,
  clans,
  rsvps,
  clanLog,
  lastSync,
  onSyncEvents,
  onApproveEvent,
  onCheckInPass,
  onUpdateTicketStatus,
  onAdjustClan,
  onLogout,
}) => {
  const [syncing, setSyncing] = useState(false);
  const [adjClan, setAdjClan] = useState(clans[0]?.name || 'Air Falcons');
  const [adjDelta, setAdjDelta] = useState(100);
  const [adjReason, setAdjReason] = useState('');
  const [ticketNotes, setTicketNotes] = useState<Record<string, string>>({});
  const [ticketStatuses, setTicketStatuses] = useState<Record<string, TicketStatus>>({});

  const approvedEvents = events.filter((e) => e.approvalStatus !== 'pending' && e.approvalStatus !== 'rejected');
  const pendingEvents = events.filter((e) => e.approvalStatus === 'pending');
  const openTickets = tickets.filter((t) => t.status === 'Open' || t.status === 'Escalated').length;
  const checkedInCount = rsvps.filter((r) => r.checkedIn).length;
  const totalCap = approvedEvents.reduce((s, e) => s + e.capacity, 0);
  const totalReg = approvedEvents.reduce((s, e) => s + e.registeredCount, 0);
  const fillRate = totalCap > 0 ? ((totalReg / totalCap) * 100).toFixed(1) : '0.0';

  const blockCounts = new Map<string, number>();
  approvedEvents.forEach((e) => blockCounts.set(e.block, (blockCounts.get(e.block) || 0) + 1));
  const blockItems = Array.from(blockCounts.entries())
    .sort((a, b) => b[1] - a[1])
    .slice(0, 7)
    .map(([label, value], i) => ({ label, value, color: i === 0 ? '#c43a3a' : '#1a1a1a' }));

  const statusItems = TICKET_STATUSES.map((st) => ({
    label: st,
    value: tickets.filter((t) => t.status === st).length,
    color: STATUS_COLORS[st],
  }));

  const catCounts = new Map<string, number>();
  tickets.forEach((t) => catCounts.set(t.category, (catCounts.get(t.category) || 0) + 1));
  const catItems = Array.from(catCounts.entries())
    .sort((a, b) => b[1] - a[1])
    .map(([label, value]) => ({ label, value, color: '#1a1a1a' }));

  const clanItems = clans.map((c) => ({ label: c.name, value: c.points, color: c.textColor }));

  const handleSync = async () => {
    setSyncing(true);
    try {
      await onSyncEvents();
    } finally {
      setSyncing(false);
    }
  };

  const handleAdjustSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!adjDelta || !adjReason.trim()) return;
    onAdjustClan(adjClan, adjDelta, adjReason.trim());
    setAdjReason('');
  };

  return (
    <div className="w-full flex-1 flex flex-col">
      <div className="px-6 py-12 text-center border-b border-[rgba(26,26,26,0.08)] bg-[#fdfcf9]">
        <span className="font-mono text-[0.65rem] uppercase tracking-[0.16em] text-[#c43a3a] font-bold">
          Protected DSW Command Center
        </span>
        <h1 className="font-serif-cormorant text-4xl sm:text-5xl italic font-normal mt-2 mb-2">
          Admin Portal &amp; Analytics
        </h1>
        <p className="text-[0.9rem] text-[rgba(26,26,26,0.62)] max-w-2xl mx-auto">
          Sync official MRU events, approve proposals, verify E-Passes to credit live Clan points, resolve tickets, and export CSV reports.
        </p>
      </div>

      <div className="max-w-[1360px] mx-auto w-full px-6 py-10 space-y-8">
        {/* Top Toolbar */}
        <div className="flex flex-wrap justify-between items-center gap-3">
          <div className="font-mono text-[0.68rem] uppercase tracking-[0.1em] text-[rgba(26,26,26,0.6)]">
            Signed in as <strong className="text-[#1a1a1a]">{user.fullName}</strong> · Role: {user.role.toUpperCase()}
          </div>
          <div className="flex flex-wrap gap-2 items-center">
            <button
              onClick={() =>
                downloadCsv(
                  'mru_events_report.csv',
                  ['ID', 'Title', 'Category', 'Date', 'Block', 'Organizer', 'Approval', 'Registered', 'Capacity'],
                  events.map((e) => [e.id, e.title, e.category, e.date, e.block, e.organizer, e.approvalStatus || 'approved', e.registeredCount, e.capacity])
                )
              }
              className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-[#1a1a1a] font-mono text-[0.65rem] uppercase hover:bg-[#1a1a1a] hover:text-white cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" /> Events CSV
            </button>
            <button
              onClick={() =>
                downloadCsv(
                  'mru_tickets_report.csv',
                  ['ID', 'Title', 'Category', 'Priority', 'Status', 'Student', 'RollNumber', 'Department'],
                  tickets.map((t) => [t.id, t.title, t.category, t.priority, t.status, t.studentName, t.studentId, t.departmentAssigned])
                )
              }
              className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-[#1a1a1a] font-mono text-[0.65rem] uppercase hover:bg-[#1a1a1a] hover:text-white cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" /> Tickets CSV
            </button>
            <button
              onClick={onLogout}
              title="Log out"
              aria-label="Log out"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#c43a3a] hover:bg-[#991b1b] text-white font-mono text-[0.65rem] uppercase cursor-pointer"
            >
              <LogOut className="w-3.5 h-3.5" /> Log Out
            </button>
          </div>
        </div>

        {/* KPIs */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          <div className="bg-[#fdfcf9] border border-[rgba(26,26,26,0.14)] p-5">
            <span className="font-mono text-[0.64rem] uppercase text-[rgba(26,26,26,0.55)]">Approved Events</span>
            <div className="font-serif-cormorant text-4xl font-semibold mt-1">{approvedEvents.length}</div>
            <div className="font-mono text-[0.64rem] text-[rgba(26,26,26,0.55)]">{pendingEvents.length} pending · {fillRate}% filled</div>
          </div>
          <div className="bg-[#fdfcf9] border border-[rgba(26,26,26,0.14)] p-5">
            <span className="font-mono text-[0.64rem] uppercase text-[rgba(26,26,26,0.55)]">Open / Escalated Tickets</span>
            <div className="font-serif-cormorant text-4xl font-semibold text-[#c43a3a] mt-1">{openTickets}</div>
            <div className="font-mono text-[0.64rem] text-[rgba(26,26,26,0.55)]">{tickets.length} total tickets</div>
          </div>
          <div className="bg-[#fdfcf9] border border-[rgba(26,26,26,0.14)] p-5">
            <span className="font-mono text-[0.64rem] uppercase text-[rgba(26,26,26,0.55)]">E-Passes Issued</span>
            <div className="font-serif-cormorant text-4xl font-semibold text-[#15803d] mt-1">{rsvps.length}</div>
            <div className="font-mono text-[0.64rem] text-[rgba(26,26,26,0.55)]">{checkedInCount} checked in</div>
          </div>
          <div className="bg-[#fdfcf9] border border-[rgba(26,26,26,0.14)] p-5">
            <span className="font-mono text-[0.64rem] uppercase text-[rgba(26,26,26,0.55)]">Leading Clan</span>
            <div className="font-serif-cormorant text-3xl font-semibold mt-1">{clans[0]?.name || '—'}</div>
            <div className="font-mono text-[0.64rem] text-[rgba(26,26,26,0.55)]">{(clans[0]?.points || 0).toLocaleString()} PTS</div>
          </div>
        </div>

        {/* SVG Analytics Charts */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-white border border-[#1a1a1a] p-6">
            <span className="font-mono text-[0.62rem] uppercase text-[#c43a3a] font-bold">Championship Telemetry</span>
            <h3 className="font-serif-cormorant text-2xl font-semibold mt-0.5 mb-2">Live 4-Clan Standings</h3>
            <HorizontalBarChart items={clanItems} />
          </div>
          <div className="bg-white border border-[#1a1a1a] p-6">
            <span className="font-mono text-[0.62rem] uppercase text-[#c43a3a] font-bold">Grievance Queue</span>
            <h3 className="font-serif-cormorant text-2xl font-semibold mt-0.5 mb-2">Tickets by Status</h3>
            <HorizontalBarChart items={statusItems} />
          </div>
          <div className="bg-white border border-[rgba(26,26,26,0.16)] p-6">
            <span className="font-mono text-[0.62rem] uppercase text-[#c43a3a] font-bold">Campus Coverage</span>
            <h3 className="font-serif-cormorant text-2xl font-semibold mt-0.5 mb-2">Approved Events by Block (A–S)</h3>
            <HorizontalBarChart items={blockItems} />
          </div>
          <div className="bg-white border border-[rgba(26,26,26,0.16)] p-6">
            <span className="font-mono text-[0.62rem] uppercase text-[#c43a3a] font-bold">Support Demand</span>
            <h3 className="font-serif-cormorant text-2xl font-semibold mt-0.5 mb-2">Tickets by Category</h3>
            <HorizontalBarChart items={catItems} />
          </div>
        </div>

        {/* Official Web Sync & Pending Event Approvals */}
        <div className="bg-white border border-[#1a1a1a] p-6">
          <div className="flex flex-wrap justify-between items-start gap-4 mb-4">
            <div>
              <span className="font-mono text-[0.62rem] uppercase text-[#c43a3a] font-bold">Moderation &amp; Official Web Sync</span>
              <h3 className="font-serif-cormorant text-2xl font-semibold">Pending Event Proposals ({pendingEvents.length})</h3>
              <p className="font-mono text-[0.66rem] text-[rgba(26,26,26,0.58)] mt-1">
                {lastSync
                  ? `Last sync (${lastSync.status.toUpperCase()}): ${lastSync.ranAt} — ${lastSync.message}`
                  : 'Sync checks official https://manavrachna.edu.in announcements (allowlisted).'}
              </p>
            </div>
            <button
              onClick={handleSync}
              disabled={syncing}
              className="inline-flex items-center gap-2 px-4 py-2 bg-[#c43a3a] hover:bg-[#991b1b] text-white font-mono text-[0.68rem] uppercase cursor-pointer disabled:opacity-60"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${syncing ? 'animate-spin' : ''}`} />
              {syncing ? 'Syncing...' : 'Sync Official MRU Events Now'}
            </button>
          </div>
          {pendingEvents.length === 0 ? (
            <p className="text-[0.82rem] text-[rgba(26,26,26,0.6)]">No pending student proposals right now.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm border-collapse">
                <thead>
                  <tr className="border-b border-[#1a1a1a] font-mono text-[0.62rem] uppercase text-[rgba(26,26,26,0.55)] text-left">
                    <th className="py-2 pr-4">Event</th>
                    <th className="py-2 pr-4">Block &amp; Date</th>
                    <th className="py-2 pr-4">Organizer</th>
                    <th className="py-2">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {pendingEvents.map((evt) => (
                    <tr key={evt.id} className="border-b border-[rgba(26,26,26,0.08)]">
                      <td className="py-2.5 pr-4 font-semibold">{evt.title}</td>
                      <td className="py-2.5 pr-4 font-mono text-[0.72rem]">{evt.block} · {evt.date}</td>
                      <td className="py-2.5 pr-4 text-[0.8rem]">{evt.organizer}</td>
                      <td className="py-2.5 flex gap-2">
                        <button onClick={() => onApproveEvent(evt.id, 'approved')} className="px-2.5 py-1 bg-[#15803d] text-white font-mono text-[0.62rem] uppercase cursor-pointer">Approve</button>
                        <button onClick={() => onApproveEvent(evt.id, 'rejected')} className="px-2.5 py-1 border border-[#1a1a1a] font-mono text-[0.62rem] uppercase cursor-pointer">Reject</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* E-Pass Check-In Desk */}
        <div className="bg-white border border-[#1a1a1a] p-6">
          <span className="font-mono text-[0.62rem] uppercase text-[#c43a3a] font-bold">Attendance &amp; Clan Points Automation</span>
          <h3 className="font-serif-cormorant text-2xl font-semibold mb-3">Recent Event E-Passes &amp; Check-In Desk</h3>
          {rsvps.length === 0 ? (
            <p className="text-[0.82rem] text-[rgba(26,26,26,0.6)]">No E-Passes generated yet. RSVP to an event in Campus Events to test live check-in &amp; Clan points.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm border-collapse">
                <thead>
                  <tr className="border-b border-[#1a1a1a] font-mono text-[0.62rem] uppercase text-[rgba(26,26,26,0.55)] text-left">
                    <th className="py-2 pr-4">Pass Code</th>
                    <th className="py-2 pr-4">Student &amp; Clan</th>
                    <th className="py-2 pr-4">Event</th>
                    <th className="py-2 pr-4">Points</th>
                    <th className="py-2">Status / Action</th>
                  </tr>
                </thead>
                <tbody>
                  {rsvps.map((r) => (
                    <tr key={r.passCode} className="border-b border-[rgba(26,26,26,0.08)]">
                      <td className="py-2.5 pr-4 font-mono text-[0.74rem] font-bold text-[#c43a3a]">{r.passCode}</td>
                      <td className="py-2.5 pr-4">
                        <div className="font-semibold">{r.studentName}</div>
                        <div className="font-mono text-[0.62rem] text-[rgba(26,26,26,0.55)]">{r.studentId} · {r.clan}</div>
                      </td>
                      <td className="py-2.5 pr-4 text-[0.8rem]">{r.eventTitle}</td>
                      <td className="py-2.5 pr-4 font-mono text-[0.74rem]">+{r.clanPoints}</td>
                      <td className="py-2.5">
                        {r.checkedIn ? (
                          <span className="inline-flex items-center gap-1 px-2.5 py-1 bg-[#f0fdf4] border border-[rgba(21,128,61,0.35)] text-[#15803d] font-mono text-[0.62rem] uppercase">
                            <CheckCircle2 className="w-3.5 h-3.5" /> Checked In
                          </span>
                        ) : (
                          <button
                            onClick={() => onCheckInPass(r.passCode)}
                            className="px-3 py-1 bg-[#1a1a1a] text-white font-mono text-[0.62rem] uppercase cursor-pointer hover:bg-[#c43a3a]"
                          >
                            Verify &amp; Award Pts
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Ticket Management & Clan Points Adjustment */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 bg-white border border-[rgba(26,26,26,0.16)] p-6">
            <span className="font-mono text-[0.62rem] uppercase text-[#c43a3a] font-bold">Official Redressal</span>
            <h3 className="font-serif-cormorant text-2xl font-semibold mb-3">Update Tickets</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-sm border-collapse">
                <thead>
                  <tr className="border-b border-[#1a1a1a] font-mono text-[0.62rem] uppercase text-[rgba(26,26,26,0.55)] text-left">
                    <th className="py-2 pr-3">ID</th>
                    <th className="py-2 pr-3">Issue</th>
                    <th className="py-2">Official Action</th>
                  </tr>
                </thead>
                <tbody>
                  {tickets.map((t) => (
                    <tr key={t.id} className="border-b border-[rgba(26,26,26,0.08)]">
                      <td className="py-2.5 pr-3 font-mono text-[0.72rem] font-bold text-[#c43a3a]">{t.id}</td>
                      <td className="py-2.5 pr-3">
                        <div className="font-semibold text-[0.82rem]">{t.title}</div>
                        <div className="font-mono text-[0.62rem] text-[rgba(26,26,26,0.55)]">{t.status} · {t.studentName}</div>
                      </td>
                      <td className="py-2.5">
                        <div className="flex flex-wrap gap-1.5">
                          <select
                            value={ticketStatuses[t.id] || t.status}
                            onChange={(e) => setTicketStatuses((p) => ({ ...p, [t.id]: e.target.value as TicketStatus }))}
                            className="px-2 py-1 border border-[rgba(26,26,26,0.22)] bg-white text-[0.72rem]"
                          >
                            {TICKET_STATUSES.map((st) => (
                              <option key={st} value={st}>{st}</option>
                            ))}
                          </select>
                          <input
                            value={ticketNotes[t.id] || ''}
                            onChange={(e) => setTicketNotes((p) => ({ ...p, [t.id]: e.target.value }))}
                            placeholder="Note..."
                            className="px-2 py-1 border border-[rgba(26,26,26,0.22)] text-[0.72rem] w-28"
                          />
                          <button
                            onClick={() => {
                              onUpdateTicketStatus(t.id, ticketStatuses[t.id] || t.status, ticketNotes[t.id] || undefined);
                              setTicketNotes((p) => ({ ...p, [t.id]: '' }));
                            }}
                            className="px-2.5 py-1 bg-[#1a1a1a] text-white font-mono text-[0.62rem] uppercase cursor-pointer"
                          >
                            Save
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="bg-white border border-[rgba(26,26,26,0.16)] p-6">
            <span className="font-mono text-[0.62rem] uppercase text-[#c43a3a] font-bold">Championship Ledger</span>
            <h3 className="font-serif-cormorant text-2xl font-semibold mb-3">Adjust Clan Points</h3>
            <form onSubmit={handleAdjustSubmit} className="space-y-3 mb-4">
              <select
                value={adjClan}
                onChange={(e) => setAdjClan(e.target.value)}
                className="w-full px-3 py-2 border border-[rgba(26,26,26,0.22)] bg-white text-sm"
              >
                {clans.map((c) => (
                  <option key={c.id} value={c.name}>{c.name} ({c.points.toLocaleString()} PTS)</option>
                ))}
              </select>
              <input
                type="number"
                value={adjDelta}
                onChange={(e) => setAdjDelta(Number(e.target.value))}
                className="w-full px-3 py-2 border border-[rgba(26,26,26,0.22)] text-sm"
                required
              />
              <input
                value={adjReason}
                onChange={(e) => setAdjReason(e.target.value)}
                placeholder="Reason (e.g., Resurrection Finals)"
                className="w-full px-3 py-2 border border-[rgba(26,26,26,0.22)] text-sm"
                required
              />
              <button type="submit" className="w-full py-2 bg-[#c43a3a] text-white font-mono text-[0.68rem] uppercase cursor-pointer">
                Apply Points
              </button>
            </form>
            {clanLog.length > 0 && (
              <div className="border-t border-[rgba(26,26,26,0.09)] pt-3 space-y-2 max-h-52 overflow-y-auto">
                {clanLog.map((entry) => (
                  <div key={entry.id} className="border-l-2 border-[#c43a3a] pl-2.5 text-[0.72rem]">
                    <div className="font-mono font-bold">
                      {entry.clanName} ({entry.delta > 0 ? `+${entry.delta}` : entry.delta})
                    </div>
                    <div className="text-[rgba(26,26,26,0.6)]">{entry.reason} · {entry.timestamp}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

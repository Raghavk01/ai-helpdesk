import express, { Request, Response } from 'express';
import dotenv from 'dotenv';
import path from 'path';
import fs from 'fs';
import os from 'os';
import crypto from 'crypto';
import { fileURLToPath } from 'url';
import { GoogleGenAI } from '@google/genai';

dotenv.config();

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const app = express();
const PORT = process.env.PORT || 3000;

app.use(express.json({ limit: '64kb' }));

// Block direct HTTP access to internal data, env files, or Python source
app.use((req: Request, res: Response, next) => {
  const reqPath = (req.path || '').toLowerCase();
  if (
    reqPath.startsWith('/data/') ||
    reqPath === '/data' ||
    reqPath.startsWith('/python_app') ||
    reqPath.startsWith('/.env') ||
    reqPath.startsWith('/.git') ||
    reqPath.includes('preview_users.json')
  ) {
    return res.status(403).json({ error: 'Forbidden' });
  }
  return next();
});

// Initialize GoogleGenAI SDK server-side
const ai = new GoogleGenAI({
  apiKey: process.env.GEMINI_API_KEY || '',
  httpOptions: {
    headers: {
      'User-Agent': 'aistudio-build',
    },
  },
});

const CAMPUS_SYSTEM_INSTRUCTION = `
You are the official AI Campus Desk Assistant for "Manav Rachna University" (MRU), located in Sector 43, Aravalli Hills, Surajkund Badkhal Road, Faridabad, Haryana, India.
Your role is to assist students, prospective applicants, faculty, and visitors with accurate, clear, empathetic, and actionable guidance regarding academic policies, campus events, verified campus blocks (Blocks A, B, C, E, F, G, H, I, J, K, L, M, N, and Q), clans, grievance ticketing, and student welfare.

Verified Campus Infrastructure & Blocks (manavrachna.edu.in):
- Block A: Main Entrance, Administration, Corporate Relations & Career Development Centre, Block A Auditorium, Intel/Mitsubishi Labs, Peace Corridor, Nescafé outlet.
- Block B: Academic Wing, Engineering Seminar Halls & Nescafé outlet.
- Block C: Honda Automotive Research Centre, Central Lawns & Academic Promenade.
- Block E: Student Facilitation Centre (SFC), Solar PV Systems & Kinwar Design Lab.
- Block F: Centre for Media & Communications / Media Shala, Radio Manav Rachna, Registrar/Scholarship Desks & Disability Support Office.
- Block G: School of Law, Mandala Auditorium ("Samvaad"), Moot Court & R.C. Lahoti Memorial Law Library.
- Block H: School of Sciences, Board Room & Registration/Counselling Desks.
- Block I: I-Block Auditorium, Management/Commerce, Quantum Computing & Network Labs, Pre-Incubation & Startup Unit (MRIIC).
- Block J: School of Education & Humanities, DSW, Sports Science Centre & Outdoor Café Courtyard.
- Block K: Faculty of Law, Constitution Memorial Foyer, K-Block Eco Reading Lounge & CST offices.
- Block L: Department of Computer Science & Technology (CST) / Engineering.
- Block M: Electronics & Communication Engineering (ECE) & Curved Glass Academic Wing.
- Block N: Mechanical Engineering (ME) & Mathematics Departments.
- Block Q: Indoor Sports Arena (Badminton, Billiards, Table Tennis, 10m Shooting Ranges), Fashion Studio, Culinary/Food Science, Physiotherapy & MRDC Wing.

The Clan System & Campus Life:
- The University features 4 official Student Clans:
  1. Wild Cats (Tigers/Panthers - Gold/Orange banner)
  2. Forest Rhinos (Green banner)
  3. Air Falcons (Cyan/Blue banner)
  4. Water Sharks (Navy/Silver banner)
- Clan points are awarded for participation in technical hackathons, cultural festivals, sports meets, and volunteering.
- Major Annual Festivals:
  - "Resurrection": Annual National Cultural Fest featuring celebrity pro-nights, battle-of-the-bands, fashion runway, and dramatics.
  - "Innoskill": Annual Innovation & Technology Fest showcasing hardware prototypes, hackathons, and robotics.
  - "Utkrisht": Inter-University Sports Championship (cricket, basketball, shooting, badminton).
  - "MRU Hustle": Inter-clan rap battle, dance-off, and street theatre championship.

Key Student Policies & Services:
- Academic Year & Add/Drop: First 2 weeks of the semester; course registrations managed via iCloudEMS portal.
- Grading System: 10-point CGPA scale (10.0 scale, with Letter Grades O, A+, A, B+, B, C, P, F).
- Grievance Redressal: Formal complaints can be filed under Academic, Finance, Hostel/Mess, IT/Wi-Fi, Library, or DSW. Resolved within 24-48 hours.
- Emergency Contacts (verified from manavrachna.edu.in):
  - MRU General Campus Enquiry: 0129-4268500 / 0129-4198000
  - MRU Proctor Office: 0129-4268280
  - Department of Student Welfare (DSW): 0129-4268668 · deanstudents@mru.edu.in (Block J, First Floor)
  - National Anti-Ragging Helpline (24/7 Toll-Free): 1800-180-5522 · helpline@antiragging.in
  - University Helpdesk Email: help@mru.edu.in

Tone & Behavior:
- Provide accurate block location details (e.g., "The Moot Court is in Block K, 2nd Floor").
- Mention relevant faculty coordinators or DSW officers when applicable.
- Keep responses encouraging, well-structured with bullet points, and collegiate.
`;

// Simple per-user sliding-window rate limiter for AI routes
const aiRateBuckets = new Map<string, number[]>();
const AI_RATE_LIMIT = 20;
const AI_RATE_WINDOW_MS = 60_000;

function checkAiRateLimit(key: string): boolean {
  const now = Date.now();
  const recent = (aiRateBuckets.get(key) || []).filter((t) => now - t < AI_RATE_WINDOW_MS);
  if (recent.length >= AI_RATE_LIMIT) {
    aiRateBuckets.set(key, recent);
    return false;
  }
  recent.push(now);
  aiRateBuckets.set(key, recent);
  return true;
}

// AI Campus Chat Endpoint (authenticated, rate-limited, input-capped)
app.post('/api/chat', async (req: Request, res: Response) => {
  const user = getAuthUser(req);
  if (!user) {
    return res.status(401).json({ error: 'Please sign in to use the AI Campus Assistant.' });
  }
  if (!checkAiRateLimit(`chat:${user.id}`)) {
    return res.status(429).json({ error: 'Rate limit reached. Please wait a minute before sending another message.' });
  }

  try {
    const rawMessage = req.body?.message;
    const conversationHistory = req.body?.conversationHistory;

    if (!rawMessage || typeof rawMessage !== 'string') {
      return res.status(400).json({ error: 'Message is required.' });
    }
    const message = rawMessage.trim().slice(0, 1200);
    if (!message) {
      return res.status(400).json({ error: 'Message cannot be empty.' });
    }

    if (!process.env.GEMINI_API_KEY) {
      return res.json({
        reply: `Thank you for reaching out to the Manav Rachna University Helpdesk. Here is the campus guidance for your query: "${message}". Please visit the DSW Office in Block J or the Registrar in Block A (Ground Floor) for immediate in-person assistance.`,
        sources: ['MRU Student Handbook', 'Department of Student Welfare (Block J)'],
      });
    }

    const contents: any[] = [];
    if (Array.isArray(conversationHistory)) {
      const recentHistory = conversationHistory.slice(-6);
      for (const turn of recentHistory) {
        if (turn && (turn.role === 'user' || turn.role === 'model')) {
          const text = String(turn.text || turn.content || '').slice(0, 1200);
          if (text) {
            contents.push({
              role: turn.role,
              parts: [{ text }],
            });
          }
        }
      }
    }

    contents.push({
      role: 'user',
      parts: [{ text: message }],
    });

    const response = await ai.models.generateContent({
      model: 'gemini-3.8-flash',
      contents,
      config: {
        systemInstruction: CAMPUS_SYSTEM_INSTRUCTION,
        temperature: 0.7,
      },
    });

    const reply = response.text || 'I apologize, but I could not formulate a response. Please check with the Student Services Desk.';
    const lower = message.toLowerCase();
    const sources: string[] = [];
    if (lower.includes('fee') || lower.includes('tuition') || lower.includes('scholarship') || lower.includes('aid')) {
      sources.push('Bursar & Financial Aid Office');
    }
    if (lower.includes('grade') || lower.includes('course') || lower.includes('transcript') || lower.includes('withdraw') || lower.includes('exam')) {
      sources.push('Office of the Registrar');
    }
    if (lower.includes('dorm') || lower.includes('hostel') || lower.includes('room') || lower.includes('housing') || lower.includes('mess')) {
      sources.push('Office of Residential Life');
    }
    if (lower.includes('book') || lower.includes('library') || lower.includes('journal') || lower.includes('study room')) {
      sources.push('Centennial Memorial Library');
    }
    if (lower.includes('wifi') || lower.includes('email') || lower.includes('login') || lower.includes('password') || lower.includes('lms')) {
      sources.push('Campus IT Services');
    }
    if (sources.length === 0) {
      sources.push('Manav Rachna University Student Services (Block J)');
    }

    return res.json({ reply, sources });
  } catch (error) {
    console.error('Error handling /api/chat:', error);
    return res.status(500).json({
      error: 'Failed to generate campus AI response.',
      reply: 'We encountered an error connecting to the campus assistant. Please submit a direct ticket or visit the Registrar in person in Block A, Ground Floor.',
      sources: ['Manav Rachna University Helpdesk'],
    });
  }
});

// AI Ticket Categorizer & Summarizer Endpoint (authenticated, rate-limited, input-capped)
app.post('/api/triage-ticket', async (req: Request, res: Response) => {
  const user = getAuthUser(req);
  if (!user) {
    return res.status(401).json({ error: 'Please sign in to use AI ticket triage.' });
  }
  if (!checkAiRateLimit(`triage:${user.id}`)) {
    return res.status(429).json({ error: 'Rate limit reached. Please wait a minute before trying again.' });
  }

  const title = String(req.body?.title || '').trim().slice(0, 160);
  const description = String(req.body?.description || '').trim().slice(0, 1500);
  try {
    if (!title && !description) {
      return res.status(400).json({ error: 'Title or description required' });
    }

    if (!process.env.GEMINI_API_KEY) {
      return res.json({
        suggestedCategory: 'Academic',
        suggestedPriority: 'Medium',
        summary: title || 'Student inquiry',
        recommendedNextStep: 'Submit ticket for departmental review.',
      });
    }

    const prompt = `Analyze this college student grievance/inquiry:
Title: ${title}
Details: ${description}

Respond in strict JSON with:
{
  "suggestedCategory": "Academic" | "Finance" | "Housing & Mess" | "IT Services" | "Library" | "Health & Counseling",
  "suggestedPriority": "Low" | "Medium" | "High" | "Urgent",
  "summary": "1-sentence concise summary of the core issue",
  "recommendedAction": "Actionable initial step or document the student should prepare"
}`;

    const response = await ai.models.generateContent({
      model: 'gemini-3.8-flash',
      contents: prompt,
      config: {
        responseMimeType: 'application/json',
      },
    });

    const parsed = JSON.parse(response.text || '{}');
    return res.json(parsed);
  } catch (err) {
    console.error('Error triaging ticket:', err);
    return res.json({
      suggestedCategory: 'Academic',
      suggestedPriority: 'Medium',
      summary: title || 'Student submission',
      recommendedAction: 'Assigned to General Student Services.',
    });
  }
});

// ---------- Secure Auth (scrypt + Bearer token in memory) ----------
interface StoredUser {
  id: string;
  username: string;
  fullName: string;
  studentId: string;
  email: string;
  clan: string;
  role: 'student' | 'admin';
  passwordHash: string;
}

// Store preview account hashes OUTSIDE the project web root so Vite can never serve them
const USERS_DIR = path.join(os.homedir(), '.mru_portal_data');
const USERS_FILE = path.join(USERS_DIR, 'preview_users.json');
const LEGACY_USERS_FILE = path.join(__dirname, 'data', 'preview_users.json');
const users = new Map<string, StoredUser>();
const sessions = new Map<string, Omit<StoredUser, 'passwordHash'>>();
let usersStoreCorrupt = false;

function migrateLegacyUsersFile(): void {
  try {
    if (!fs.existsSync(LEGACY_USERS_FILE)) return;
    fs.mkdirSync(USERS_DIR, { recursive: true, mode: 0o700 });
    if (!fs.existsSync(USERS_FILE)) {
      fs.copyFileSync(LEGACY_USERS_FILE, USERS_FILE);
      fs.chmodSync(USERS_FILE, 0o600);
    }
    fs.unlinkSync(LEGACY_USERS_FILE);
  } catch (err) {
    console.error('Failed migrating legacy preview_users.json outside web root:', err);
  }
}

function loadUsersFromDisk(): void {
  migrateLegacyUsersFile();
  if (!fs.existsSync(USERS_FILE)) return;
  try {
    const raw = fs.readFileSync(USERS_FILE, 'utf-8');
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      throw new Error('Account store JSON is not an array');
    }
    for (const item of parsed) {
      if (item && typeof item.username === 'string' && typeof item.passwordHash === 'string' && (item.role === 'student' || item.role === 'admin')) {
        users.set(item.username.toLowerCase(), item as StoredUser);
      }
    }
  } catch (err) {
    usersStoreCorrupt = true;
    console.error('Corrupt preview account store detected; refusing to overwrite automatically:', err);
    try {
      const backup = `${USERS_FILE}.corrupt.${Date.now()}`;
      fs.copyFileSync(USERS_FILE, backup);
      fs.chmodSync(backup, 0o600);
    } catch (backupErr) {
      console.error('Could not back up corrupt account store:', backupErr);
    }
  }
}

function saveUsersToDisk(): void {
  if (usersStoreCorrupt) {
    throw new Error('Account store is currently corrupted; refusing to overwrite existing data.');
  }
  fs.mkdirSync(USERS_DIR, { recursive: true, mode: 0o700 });
  const tmpFile = `${USERS_FILE}.${process.pid}.tmp`;
  fs.writeFileSync(tmpFile, JSON.stringify(Array.from(users.values()), null, 2), { encoding: 'utf-8', mode: 0o600 });
  fs.renameSync(tmpFile, USERS_FILE);
}

function hashPassword(password: string): string {
  const salt = crypto.randomBytes(16).toString('hex');
  const derived = crypto.scryptSync(password, salt, 64).toString('hex');
  return `${salt}:${derived}`;
}

function verifyPassword(stored: string, password: string): boolean {
  const parts = stored.split(':');
  if (parts.length !== 2) return false;
  const [salt, expectedHex] = parts;
  const derived = crypto.scryptSync(password, salt, 64);
  const expected = Buffer.from(expectedHex, 'hex');
  if (derived.length !== expected.length) return false;
  return crypto.timingSafeEqual(derived, expected);
}

function hasAdminUser(): boolean {
  for (const u of users.values()) {
    if (u.role === 'admin') return true;
  }
  return false;
}

loadUsersFromDisk();

// Optional environment-supplied admin password (never hardcoded)
if (process.env.MRU_ADMIN_PASSWORD && process.env.MRU_ADMIN_PASSWORD.trim().length > 0 && !users.has('admin')) {
  users.set('admin', {
    id: 'usr-admin-env',
    username: 'admin',
    fullName: 'DSW Portal Administrator',
    studentId: 'MRU-ADMIN-01',
    email: 'dsw@mru.edu.in',
    clan: 'Wild Cats',
    role: 'admin',
    passwordHash: hashPassword(process.env.MRU_ADMIN_PASSWORD.trim()),
  });
}

function getAuthUser(req: Request): Omit<StoredUser, 'passwordHash'> | null {
  const header = req.headers.authorization || '';
  if (!header.startsWith('Bearer ')) return null;
  const token = header.slice(7).trim();
  return sessions.get(token) || null;
}

function sanitizeUser(u: StoredUser): Omit<StoredUser, 'passwordHash'> {
  const { passwordHash: _omit, ...safe } = u;
  return safe;
}

function issueSession(u: StoredUser): { token: string; user: Omit<StoredUser, 'passwordHash'> } {
  const token = crypto.randomBytes(32).toString('hex');
  const safe = sanitizeUser(u);
  sessions.set(token, safe);
  return { token, user: safe };
}

app.get('/api/auth/status', (req: Request, res: Response) => {
  return res.json({
    adminMissing: !hasAdminUser(),
    user: getAuthUser(req),
  });
});

app.post('/api/auth/register', (req: Request, res: Response) => {
  const username = String(req.body?.username || '').trim().toLowerCase();
  const fullName = String(req.body?.fullName || '').trim().slice(0, 100);
  const studentId = String(req.body?.studentId || '').trim().slice(0, 40);
  const email = String(req.body?.email || '').trim().slice(0, 120);
  const clan = String(req.body?.clan || 'Wild Cats').trim();
  const password = String(req.body?.password || '');

  if (username.length < 3) {
    return res.status(400).json({ error: 'Username must be at least 3 characters.' });
  }
  if (password.length < 6) {
    return res.status(400).json({ error: 'Password must be at least 6 characters.' });
  }
  if (users.has(username)) {
    return res.status(409).json({ error: 'That username is already registered.' });
  }
  const allowedClans = new Set(['Air Falcons', 'Wild Cats', 'Forest Rhinos', 'Water Sharks']);
  const user: StoredUser = {
    id: `usr-${crypto.randomUUID()}`,
    username,
    fullName: fullName || username,
    studentId,
    email,
    clan: allowedClans.has(clan) ? clan : 'Wild Cats',
    role: 'student',
    passwordHash: hashPassword(password),
  };
  users.set(username, user);
  try {
    saveUsersToDisk();
  } catch (err) {
    users.delete(username);
    console.error('Failed saving new user account:', err);
    return res.status(500).json({ error: 'Could not save account right now. Please try again later.' });
  }
  return res.status(201).json(issueSession(user));
});

app.post('/api/auth/login', (req: Request, res: Response) => {
  const username = String(req.body?.username || '').trim().toLowerCase();
  const password = String(req.body?.password || '');
  const expectedRole = req.body?.expectedRole === 'admin' || req.body?.expectedRole === 'student'
    ? req.body.expectedRole
    : null;
  const found = users.get(username);
  if (!found || !verifyPassword(found.passwordHash, password)) {
    return res.status(401).json({ error: 'Invalid username or password.' });
  }
  if (expectedRole === 'admin' && found.role !== 'admin') {
    return res.status(403).json({
      error: 'That account is a Student account, not an Administrator. Please use an Admin account on this page.',
    });
  }
  if (expectedRole === 'student' && found.role !== 'student') {
    return res.status(403).json({
      error: 'That is an Administrator account. Please sign in on the dedicated Admin Login page.',
    });
  }
  return res.json(issueSession(found));
});

app.post('/api/auth/logout', (req: Request, res: Response) => {
  const header = req.headers.authorization || '';
  if (header.startsWith('Bearer ')) {
    sessions.delete(header.slice(7).trim());
  }
  return res.json({ ok: true });
});

// ---------- Allowlisted Official MRU Web Event Sync ----------
const MRU_ALLOWED_HOSTS = new Set(['manavrachna.edu.in', 'www.manavrachna.edu.in']);
const MRU_OFFICIAL_FEEDS = [
  'https://manavrachna.edu.in/university/events/',
  'https://manavrachna.edu.in/university/news/',
  'https://manavrachna.edu.in/',
];

function inferMruBlock(text: string): string {
  const m = text.match(/\bBlock\s*[-–]?\s*([ABCEFGHIJKLMNQ])\b/i);
  if (m) return `Block ${m[1].toUpperCase()}`;
  const lower = text.toLowerCase();
  if (/auditorium|convocation|samvaad/.test(lower)) return 'Block M';
  if (/library|o\.?p\.?\s*bhalla/.test(lower)) return 'Block H';
  if (/moot|law/.test(lower)) return 'Block K';
  if (/mriic|fablab|startup|incubation/.test(lower)) return 'Block I';
  if (/shooting|sports|cricket|utkrisht|badminton/.test(lower)) return 'Block Q';
  if (/hack|icass|ai\b|cloud|cse|cst/.test(lower)) return 'Block I';
  if (/amphitheatre|lawn|hustle/.test(lower)) return 'Block C';
  if (/peace hall|vivekananda|conclave/.test(lower)) return 'Block E';
  if (/dsw|clan|cultural|resurrection/.test(lower)) return 'Block J';
  return 'Block A';
}

function isAllowedMruUrl(url: string): boolean {
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'https:' && MRU_ALLOWED_HOSTS.has(parsed.hostname.toLowerCase());
  } catch {
    return false;
  }
}

app.post('/api/events/sync', async (req: Request, res: Response) => {
  const user = getAuthUser(req);
  if (!user || user.role !== 'admin') {
    return res.status(401).json({ error: 'Administrator sign-in required to sync official events.' });
  }

  const discovered = new Map<string, any>();
  const errors: string[] = [];
  let sourcesOk = 0;

  for (const feedUrl of MRU_OFFICIAL_FEEDS) {
    if (!isAllowedMruUrl(feedUrl)) continue;
    try {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 8000);
      const resp = await fetch(feedUrl, {
        signal: controller.signal,
        redirect: 'manual',
        headers: { 'User-Agent': 'MRU-Student-Portal-EventSync/1.0' },
      });
      clearTimeout(timeout);
      if (!resp.ok) {
        errors.push(`HTTP ${resp.status} from ${feedUrl}`);
        continue;
      }
      sourcesOk += 1;
      const html = (await resp.text()).slice(0, 1_500_000);

      // Parse JSON-LD Event schemas first
      const ldMatches = html.matchAll(/<script[^>]+type=["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script>/gi);
      for (const m of ldMatches) {
        try {
          const payload = JSON.parse(m[1].trim());
          const nodes = Array.isArray(payload) ? payload : payload?.['@graph'] || [payload];
          for (const item of nodes) {
            if (item?.['@type'] === 'Event' && typeof item.name === 'string' && item.name.length >= 8) {
              const title = item.name.trim().slice(0, 140);
              const venue = typeof item.location === 'string' ? item.location : item.location?.name || '';
              const dateMatch = String(item.startDate || '').match(/\d{4}-\d{2}-\d{2}/);
              const link = isAllowedMruUrl(String(item.url || '')) ? String(item.url) : feedUrl;
              const id = `EVT-WEB-${crypto.createHash('sha256').update(`${title.toLowerCase()}::${link}`).digest('hex').slice(0, 10).toUpperCase()}`;
              const block = inferMruBlock(`${title} ${venue}`);
              discovered.set(id, {
                id,
                title,
                subtitle: 'Auto-synced from official Manav Rachna University announcement',
                category: 'Academic & Symposium',
                date: dateMatch ? dateMatch[0] : new Date().toISOString().slice(0, 10),
                time: 'See Official Notice',
                block,
                venueDetails: venue ? venue.slice(0, 140) : `${block} · Manav Rachna University Campus`,
                organizer: 'Manav Rachna University (Official Web Announcement)',
                facultyCoordinator: { name: 'Department Coordinator', designation: 'Listed on official notice', contact: 'info@mru.edu.in' },
                studentCoordinator: { name: 'DSW Helpdesk', clanOrBranch: 'Block J Student Activity Centre', contact: '0129-4268668' },
                description: String(item.description || 'Official campus event announcement fetched from manavrachna.edu.in.').replace(/<[^>]+>/g, ' ').trim().slice(0, 480),
                highlights: ['Synced from official MRU web source', 'Verify final schedule on the official link'],
                registrationStatus: 'Open',
                approvalStatus: 'pending',
                capacity: 200,
                registeredCount: 0,
                clanPointsAwarded: 250,
                entryFee: 'See Official Notice',
                sourceType: 'web_feed',
                sourceUrl: link,
              });
            }
          }
        } catch {
          // ignore malformed JSON-LD block
        }
      }
    } catch (err: any) {
      errors.push(err?.message || `Failed fetching ${feedUrl}`);
    }
  }

  const events = Array.from(discovered.values());
  const status = sourcesOk === 0 ? 'error' : errors.length > 0 ? 'partial' : 'ok';
  const message =
    sourcesOk === 0
      ? `Could not reach manavrachna.edu.in (${errors[0] || 'network unavailable'}).`
      : `Checked ${sourcesOk}/${MRU_OFFICIAL_FEEDS.length} official MRU feeds: ${events.length} structured event notice(s) found.`;

  return res.json({
    status,
    events,
    eventsSeen: events.length,
    message,
    ranAt: new Date().toISOString().slice(0, 16).replace('T', ' '),
  });
});

// Vite middleware in dev or static files in production
async function startServer() {
  if (process.env.NODE_ENV !== 'production') {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    app.use(express.static(path.join(__dirname, 'dist')));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(__dirname, 'dist', 'index.html'));
    });
  }

  app.listen(PORT, () => {
    console.log(`Server running on http://localhost:${PORT}`);
  });
}

startServer();

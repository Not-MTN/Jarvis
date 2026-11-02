import {
  PlannerClient,
  widgetBundle,
  agendaForDay,
  todayISO,
  upcomingReminders,
  studentPanelView,
  PlannerApiError
} from './plannerClient';
import * as fs from 'fs';
import * as path from 'path';
import * as http from 'http';

const envPath = path.join(__dirname, '.env');
if (fs.existsSync(envPath)) {
  const envContent = fs.readFileSync(envPath, 'utf-8');
  for (const line of envContent.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) continue;
    const [k, ...v] = trimmed.split('=');
    if (k && v.length) process.env[k.trim()] = v.join('=').trim();
  }
}

const baseUrl = (process.env.PLANNER_URL || '').trim().replace(/\/+$/, '');
const token = (process.env.PLANNER_TOKEN || '').trim();
const vaultKey = (process.env.PLANNER_VAULT_KEY || '').trim();

const STATUS_PATH = 'C:\\Jarvis\\storage\\planner_status.json';
const planner = new PlannerClient({ baseUrl, token, vaultKey });

let cachedStatus: any = {
  connected: false,
  vaultVersion: 0,
  lastSync: 'Never',
  openTaskCount: 0,
  overdueCount: 0,
  completedTodayCount: 0,
  tasks: [],
  overdueTasks: [],
  completedToday: [],
  eventsToday: [],
  allEvents: [],
  planLessonsToday: [],
  nextReminders: [],
  agendaToday: { tasksDue: [], overdue: [], events: [], fixedClasses: [], planItems: [] },
  studentPanel: null
};

async function pullAndCompute(): Promise<any> {
  try {
    const { state, version } = await planner.pull();
    const today = todayISO();
    const widget = widgetBundle(state);
    const agenda = agendaForDay(state, today);
    const student = studentPanelView(state);
    const reminders = upcomingReminders(state, { withinMinutes: 60 * 24 * 7, limit: 15 });

    const openTasks = (widget.openTasks || []).map((t: any) => ({
      id: t.id,
      title: t.title,
      dueDate: t.dueDate || null,
      dueTime: t.dueTime || null,
      priority: t.priority || 'medium',
      note: t.note || ''
    }));

    cachedStatus = {
      connected: true,
      vaultVersion: version,
      lastSync: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
      todayISO: today,
      openTaskCount: openTasks.length,
      overdueCount: (widget.overdueTasks || []).length,
      completedTodayCount: (widget.completedToday || []).length,
      tasks: openTasks,
      overdueTasks: widget.overdueTasks || [],
      completedToday: widget.completedToday || [],
      eventsToday: widget.eventsToday || [],
      allEvents: (state as any).events || [],
      planLessonsToday: widget.planLessonsToday || [],
      nextReminders: reminders || [],
      agendaToday: {
        tasksDue: agenda.tasksDue || [],
        overdue: agenda.overdue || [],
        events: agenda.events || [],
        fixedClasses: agenda.fixedClasses || [],
        planItems: agenda.planItems || []
      },
      studentPanel: student ? {
        homework: student.homework || [],
        exams: student.exams || [],
        plans: student.plans || [],
        fixedClasses: student.fixedClasses || []
      } : null
    };

    fs.writeFileSync(STATUS_PATH, JSON.stringify(cachedStatus, null, 2), 'utf-8');
    return cachedStatus;
  } catch (err: any) {
    console.error('[PLANNER PULL ERROR]:', err.message || err);
    return cachedStatus;
  }
}

async function executeAction(act: any): Promise<{ ok: boolean; message: string; version?: number; status?: any }> {
  try {
    let version = 0;
    let message = '';

    if (act.type === 'add_task') {
      version = await planner.addTask({
        title: act.title,
        dueDate: act.dueDate || todayISO(),
        dueTime: act.dueTime || undefined,
        priority: act.priority || 'medium',
        note: act.note || ''
      });
      message = `Added task "${act.title}" to your Planner (Vault v${version}).`;
    } 
    else if (act.type === 'complete_task') {
      let targetId = act.id;
      let targetTitle = act.title || '';
      if (!targetId && targetTitle) {
        const { state } = await planner.pull();
        const w = widgetBundle(state);
        const found = (w.openTasks || []).find((t: any) =>
          t.title.toLowerCase().includes(targetTitle.toLowerCase())
        );
        if (found) {
          targetId = found.id;
          targetTitle = found.title;
        }
      }
      if (!targetId) throw new Error(`No open task matching "${targetTitle}".`);
      version = await planner.completeTask(targetId, act.completed !== false);
      message = `Completed "${targetTitle || targetId}" (Vault v${version}).`;
    } 
    else if (act.type === 'update_task') {
      let targetId = act.id;
      if (!targetId && act.title) {
        const { state } = await planner.pull();
        const w = widgetBundle(state);
        const found = (w.openTasks || []).find((t: any) =>
          t.title.toLowerCase().includes(act.title.toLowerCase())
        );
        if (found) targetId = found.id;
      }
      if (!targetId) throw new Error(`Task not found.`);
      version = await planner.updateTask(targetId, act.patch || {});
      message = `Updated task (Vault v${version}).`;
    } 
    else if (act.type === 'remove_task') {
      let targetId = act.id;
      let targetTitle = act.title || '';
      if (!targetId && targetTitle) {
        const { state } = await planner.pull();
        const allTasks = (state as any).tasks || [];
        const found = allTasks.find((t: any) =>
          t.title.toLowerCase().includes(targetTitle.toLowerCase())
        );
        if (found) {
          targetId = found.id;
          targetTitle = found.title;
        }
      }
      if (!targetId) throw new Error(`Task "${targetTitle}" not found.`);
      version = await planner.removeTask(targetId);
      message = `Removed task "${targetTitle || targetId}" (Vault v${version}).`;
    } 
    else if (act.type === 'add_event') {
      version = await planner.addEvent({
        title: act.title,
        date: act.date || todayISO(),
        startTime: act.startTime || '09:00',
        endTime: act.endTime || '10:00',
        important: Boolean(act.important)
      });
      message = `Scheduled event "${act.title}" on ${act.date || todayISO()} at ${act.startTime || '09:00'} (Vault v${version}).`;
    } 
    else if (act.type === 'remove_event') {
      let targetId = act.id;
      let targetTitle = act.title || '';
      if (!targetId && targetTitle) {
        const { state } = await planner.pull();
        const events = (state as any).events || [];
        const found = events.find((e: any) =>
          e.title.toLowerCase().includes(targetTitle.toLowerCase())
        );
        if (found) {
          targetId = found.id;
          targetTitle = found.title;
        }
      }
      if (!targetId) throw new Error(`Event "${targetTitle}" not found.`);
      version = await planner.removeEvent(targetId);
      message = `Removed event "${targetTitle || targetId}" (Vault v${version}).`;
    } 
    else if (act.type === 'remove_student_plan') {
      let targetId = act.id;
      if (!targetId && act.title) {
        const { state } = await planner.pull();
        const sp = studentPanelView(state);
        const found = (sp?.plans || []).find((p: any) =>
          p.title.toLowerCase().includes(act.title.toLowerCase())
        );
        if (found) targetId = found.id;
      }
      if (!targetId) throw new Error(`Student plan not found.`);
      version = await planner.removeStudentPlan(targetId);
      message = `Removed student plan (Vault v${version}).`;
    } 
    else if (act.type === 'sync') {
      await pullAndCompute();
      return { ok: true, message: 'Synchronized with Vercel.', version: cachedStatus.vaultVersion, status: cachedStatus };
    }

    const fresh = await pullAndCompute();
    return { ok: true, message, version, status: fresh };
  } catch (err: any) {
    const msg = err instanceof PlannerApiError ? `${err.code}: ${err.message}` : (err.message || String(err));
    console.error('[PLANNER MUTATION ERROR]:', msg);
    return { ok: false, message: msg, status: cachedStatus };
  }
}

const server = http.createServer(async (req, res) => {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');

  if (req.method === 'OPTIONS') {
    res.writeHead(200);
    res.end();
    return;
  }

  if (req.method === 'GET' && req.url === '/status') {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify(cachedStatus));
    return;
  }

  if (req.method === 'POST' && req.url === '/action') {
    let body = '';
    req.on('data', chunk => { body += chunk; });
    req.on('end', async () => {
      try {
        const payload = JSON.parse(body || '{}');
        const result = await executeAction(payload);
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify(result));
      } catch (e: any) {
        res.writeHead(400, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ ok: false, message: e.message }));
      }
    });
    return;
  }

  res.writeHead(404);
  res.end();
});

async function start() {
  await pullAndCompute();
  setInterval(pullAndCompute, 5000); // Live poll every 5 seconds
  server.listen(17778, '127.0.0.1', () => {
    console.log('⚡ [PLANNER RPC DAEMON] Live on http://127.0.0.1:17778');
  });
}

start();
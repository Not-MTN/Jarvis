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

// Load .env secrets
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

const STATUS_PATH = 'C:\\Jarvis\\planner_status.json';
const ACTION_PATH = 'C:\\Jarvis\\planner_action.json';
const RESULT_PATH = 'C:\\Jarvis\\planner_result.json';
const NOTIF_PATH  = 'C:\\Jarvis\\planner_notifications.json';

const planner = new PlannerClient({ baseUrl, token, vaultKey });
const seenReminders = new Set<string>();
let isMutating = false;

function emitNotification(app: string, title: string, message: string) {
  try {
    let queue: any[] = [];
    if (fs.existsSync(NOTIF_PATH)) {
      queue = JSON.parse(fs.readFileSync(NOTIF_PATH, 'utf-8'));
    }
    queue.push({ app, title, message, time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) });
    fs.writeFileSync(NOTIF_PATH, JSON.stringify(queue, null, 2), 'utf-8');
  } catch (e) {}
}

function writeResult(res: any) {
  try {
    fs.writeFileSync(RESULT_PATH, JSON.stringify({ ...res, timestamp: Date.now() }, null, 2), 'utf-8');
  } catch (e) {}
}

async function syncVault(): Promise<any> {
  try {
    const { state, version } = await planner.pull();
    const today = todayISO();
    const widget = widgetBundle(state);
    const agenda = agendaForDay(state, today);
    const student = studentPanelView(state);
    const reminders = upcomingReminders(state, { withinMinutes: 60 * 24, limit: 20 });

    for (const r of reminders) {
      const key = `${r.kind}:${r.id}:${r.startsAt}`;
      if (!seenReminders.has(key)) {
        seenReminders.add(key);
        emitNotification('Planner Reminder', r.title, r.time ? `Scheduled at ${r.time}` : 'Due today');
      }
    }

    const openTasks = (widget.openTasks || []).map((t: any) => ({
      id: t.id,
      title: t.title,
      dueDate: t.dueDate || null,
      dueTime: t.dueTime || null,
      priority: t.priority || 'medium',
      note: t.note || ''
    }));

    const fullStatus = {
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
      nextReminders: widget.nextReminders || [],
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

    fs.writeFileSync(STATUS_PATH, JSON.stringify(fullStatus, null, 2), 'utf-8');
    return fullStatus;
  } catch (err: any) {
    console.error('[PLANNER SYNC ERROR]:', err.message || err);
    return null;
  }
}

async function processActionQueue() {
  if (isMutating || !fs.existsSync(ACTION_PATH)) return;
  isMutating = true;

  try {
    const raw = fs.readFileSync(ACTION_PATH, 'utf-8');
    fs.unlinkSync(ACTION_PATH);
    const act = JSON.parse(raw);
    const reqId = act.requestId || String(Date.now());
    console.log(`\n⚡ [EXECUTING PLANNER ACTION]: ${act.type}`, act);

    let newVersion: number | null = null;
    let message = '';

    if (act.type === 'add_task') {
      newVersion = await planner.addTask({
        title: act.title,
        dueDate: act.dueDate || todayISO(),
        dueTime: act.dueTime || undefined,
        priority: act.priority || 'medium',
        note: act.note || ''
      });
      message = `Added task "${act.title}" (Vault v${newVersion}).`;
      emitNotification('Planner', 'Task Added', act.title);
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
      if (!targetId) throw new Error(`Could not find an open task matching "${targetTitle}".`);
      newVersion = await planner.completeTask(targetId, act.completed !== false);
      message = `Completed task "${targetTitle || targetId}" (Vault v${newVersion}).`;
      emitNotification('Planner', 'Task Completed', targetTitle || targetId);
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
      if (!targetId) throw new Error(`Task not found for update.`);
      newVersion = await planner.updateTask(targetId, act.patch || {});
      message = `Updated task (Vault v${newVersion}).`;
      emitNotification('Planner', 'Task Updated', act.title || targetId);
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
      if (!targetId) throw new Error(`Could not find task "${targetTitle}" to remove.`);
      newVersion = await planner.removeTask(targetId);
      message = `Removed task "${targetTitle || targetId}" (Vault v${newVersion}).`;
      emitNotification('Planner', 'Task Removed', targetTitle || targetId);
    } 
    else if (act.type === 'add_event') {
      newVersion = await planner.addEvent({
        title: act.title,
        date: act.date || todayISO(),
        startTime: act.startTime || '09:00',
        endTime: act.endTime || '10:00',
        important: Boolean(act.important)
      });
      message = `Scheduled event "${act.title}" on ${act.date || todayISO()} at ${act.startTime || '09:00'} (Vault v${newVersion}).`;
      emitNotification('Planner', 'Event Scheduled', act.title);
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
      if (!targetId) throw new Error(`Could not find event "${targetTitle}" to remove.`);
      newVersion = await planner.removeEvent(targetId);
      message = `Removed event "${targetTitle || targetId}" (Vault v${newVersion}).`;
      emitNotification('Planner', 'Event Removed', targetTitle || targetId);
    } 
    else if (act.type === 'remove_student_plan') {
      let targetId = act.id;
      let targetTitle = act.title || '';
      if (!targetId && targetTitle) {
        const { state } = await planner.pull();
        const panel = studentPanelView(state);
        const found = (panel?.plans || []).find((p: any) =>
          p.title.toLowerCase().includes(targetTitle.toLowerCase())
        );
        if (found) {
          targetId = found.id;
          targetTitle = found.title;
        }
      }
      if (!targetId) throw new Error(`Could not find student plan "${targetTitle}".`);
      newVersion = await planner.removeStudentPlan(targetId);
      message = `Removed student plan "${targetTitle || targetId}" (Vault v${newVersion}).`;
      emitNotification('Planner', 'Student Plan Removed', targetTitle || targetId);
    } 
    else if (act.type === 'sync_now') {
      await syncVault();
      message = 'Planner synchronized.';
    }

    await syncVault();
    console.log(`✅ [PLANNER SUCCESS]: ${message}`);
    writeResult({ requestId: reqId, ok: true, version: newVersion, message });
  } catch (err: any) {
    const errMsg = err instanceof PlannerApiError ? `Planner API Error (${err.code}): ${err.message}` : (err.message || String(err));
    console.error(`❌ [PLANNER ACTION FAILED]:`, errMsg);
    writeResult({ ok: false, error: errMsg });
  } finally {
    isMutating = false;
  }
}

async function main() {
  console.log('====================================================');
  console.log('⚡ JARVIS OFFICIAL PLANNER SDK BRIDGE ONLINE');
  console.log(`🔗 Endpoint: ${baseUrl}`);
  console.log('====================================================');
  await syncVault();
  setInterval(processActionQueue, 400);      // Poll actions every 400ms for instant writes
  setInterval(syncVault, 45 * 1000);         // Background sync every 45s
}

main();
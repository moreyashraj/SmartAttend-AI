const $ = (id) => document.getElementById(id);
const state = { db: null, modules: null, students: [], checkIns: [], sessions: [], events: [], sessionStatus: null, cameraStatus: null, connected: false };
const FIREBASE_VERSION = "11.10.0";

function notice(message, type = "info") {
  const el = $("notice");
  el.textContent = message;
  el.className = `notice ${type}`;
  if (type !== "error") setTimeout(() => el.classList.add("hidden"), 5000);
}
function escapeHtml(value = "") {
  return String(value).replace(/[&<>"']/g, c => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }[c]));
}
function asDate(value) {
  if (!value) return null;
  if (typeof value?.toDate === "function") return value.toDate();
  if (typeof value === "number") return new Date(value);
  if (typeof value === "string") return new Date(value);
  if (value?.seconds) return new Date(value.seconds * 1000);
  return null;
}
function formatDate(value) {
  const d = asDate(value);
  return d && !Number.isNaN(d.getTime()) ? d.toLocaleString("en-IN") : "—";
}
function showPage(name) {
  document.querySelectorAll(".page").forEach(p => p.classList.toggle("hidden", p.id !== `page-${name}`));
  document.querySelectorAll(".nav").forEach(b => b.classList.toggle("active", b.dataset.page === name));
  $("pageTitle").textContent = ({overview:"Overview",students:"Students",attendance:"Attendance",sessions:"Sessions",events:"Camera Events"})[name] || "Overview";
}
function table(headers, rows, empty = "No records found.") {
  if (!rows.length) return `<p class="empty">${escapeHtml(empty)}</p>`;
  return `<table><thead><tr>${headers.map(h=>`<th>${escapeHtml(h)}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table>`;
}
function render() {
  $("statStudents").textContent = state.students.length;
  const today = new Date(); today.setHours(0,0,0,0);
  $("statCheckins").textContent = state.checkIns.filter(c => { const d = asDate(c.timestamp || c.created_at || c.checked_in_at); return d && d >= today; }).length;
  const active = state.sessions.find(s => s.status === "active");
  $("statSession").textContent = active ? "Active" : "None";
  $("statSessionSub").textContent = active ? (active.name || "Unnamed session") : "No active session";
  $("statEvents").textContent = state.events.length;
  const recent = [...state.checkIns].sort((a,b)=>(asDate(b.timestamp)?.getTime()||0)-(asDate(a.timestamp)?.getTime()||0)).slice(0,6);
  $("recentCheckins").innerHTML = table(["Student ID","Status","Time"], recent.map(c=>`<tr><td>${escapeHtml(c.student_id||"—")}</td><td>${escapeHtml(c.status||"checked in")}</td><td>${escapeHtml(formatDate(c.timestamp||c.created_at))}</td></tr>`), "No check-ins have been recorded yet.");
  $("studentsTable").innerHTML = table(["Student ID","Name","RFID UID","Status"], [...state.students].sort((a,b)=>(a.student_id||"").localeCompare(b.student_id||"")).map(s=>`<tr><td><strong>${escapeHtml(s.student_id||"—")}</strong></td><td>${escapeHtml(s.name||"—")}</td><td><code>${escapeHtml(s.card_uid||"Unassigned")}</code></td><td><span class="pill ${s.active===false?"muted-pill":"good"}">${s.active===false?"Inactive":"Active"}</span></td></tr>`), "No students registered yet.");
  const query = ($("attendanceSearch").value || "").toLowerCase();
  const studentsById = Object.fromEntries(state.students.map(s=>[s.student_id,s]));
  const filtered = [...state.checkIns].filter(c => `${c.student_id||""} ${studentsById[c.student_id]?.name||""}`.toLowerCase().includes(query)).sort((a,b)=>(asDate(b.timestamp)?.getTime()||0)-(asDate(a.timestamp)?.getTime()||0));
  $("attendanceTable").innerHTML = table(["Student ID","Name","Status","Source","Time"], filtered.map(c=>`<tr><td>${escapeHtml(c.student_id||"—")}</td><td>${escapeHtml(studentsById[c.student_id]?.name||c.student_name||"—")}</td><td>${escapeHtml(c.status||"checked in")}</td><td>${escapeHtml(c.source||"—")}</td><td>${escapeHtml(formatDate(c.timestamp||c.created_at))}</td></tr>`), "No attendance records yet.");
  
  $("sessionsTable").innerHTML = table(
    ["Session", "Status", "Start", "End", "Action"],
    [...state.sessions]
      .sort((a, b) =>
        (asDate(b.started_at)?.getTime() || 0) -
        (asDate(a.started_at)?.getTime() || 0)
      )
      .map(s => `
        <tr>
          <td>${escapeHtml(s.name || s.session_name || "Unnamed session")}</td>
          <td>
            <span class="pill ${s.status === "active" ? "good" : "muted-pill"}">
              ${escapeHtml(s.status || "unknown")}
            </span>
          </td>
          <td>${escapeHtml(formatDate(s.started_at))}</td>
          <td>${escapeHtml(formatDate(s.ended_at))}</td>
          <td>
            ${s.status === "active"
              ? `<button type="button" class="end-session-btn"
                   data-end-session="${escapeHtml(s._doc_id)}">
                   End session
                 </button>`
              : "—"}
          </td>
        </tr>
      `),
    "No sessions created yet."
  );

  $("eventsTable").innerHTML = table(
 
  ["Event", "Track ID", "Event Type", "Details", "Review", "Time"],
  [...state.events]
    .sort((a, b) =>
      (asDate(b.timestamp || b.created_at)?.getTime() || 0) -
      (asDate(a.timestamp || a.created_at)?.getTime() || 0)
    )
    .map(e => {
      const alert =
        e.event_type === "simulated_early_departure" ||
        e.event_type === "possible_departure" ||
        e.event_type === "possible_exit" ||
        e.attendance_status === "LEFT EARLY" ||
        e.review_required === true;

      return `<tr>
        <td>${escapeHtml(e.event_id || e.id || e._doc_id || "—")}</td>
        <td>${escapeHtml(e.track_id ?? "Anonymous")}</td>
        <td>${escapeHtml(alert ? "⚠️ Possible Departure" : (e.event_type || e.type || "Camera Event"))}</td>
        <td>${alert
          ? `Track missing for ${escapeHtml(e.missing_seconds ?? "—")} seconds. Attendance unchanged.`
          : escapeHtml(e.attendance_status || "Normal event")}
        </td>
        <td>${escapeHtml(alert ? "Review Required" : (e.review_status || "—"))}</td>
        <td>${escapeHtml(formatDate(e.timestamp || e.created_at))}</td>
      </tr>`;
    }),
  "No camera events yet."
);

  const cs = state.cameraStatus || state.sessionStatus;
  $("cameraStatus").innerHTML = cs ? `<span class="dot ${cs.camera_online===true||cs.connected===true?"live":""}"></span><div><strong>${cs.camera_online===true||cs.connected===true?"Camera reported online":"Camera status received"}</strong><p>${escapeHtml(cs.last_heartbeat ? "Last heartbeat: "+formatDate(cs.last_heartbeat) : "Status from Firebase; not a direct camera test.")}</p></div>` : `<span class="dot"></span><div><strong>No camera status record</strong><p>Waiting for camera_status or session_status/current_session.</p></div>`;
}
function setConnected(ok, message) {
  state.connected = ok;
  $("connectionDot").className = `dot ${ok ? "live" : ""}`;
  $("connectionText").textContent = message;
}
async function initFirebase() {
  const cfg = window.SMARTATTEND_FIREBASE_CONFIG;
  if (!cfg || !cfg.apiKey || cfg.apiKey.includes("YOUR_") || !cfg.projectId || !cfg.appId) {
    setConnected(false, "Firebase config missing");
    notice("Firebase is not configured. Create firebase-config.js from firebase-config.example.js and enter your Web App config.", "error");
    return;
  }
  try {
    const [appMod, dbMod, authMod] = await Promise.all([
      import(`https://www.gstatic.com/firebasejs/${FIREBASE_VERSION}/firebase-app.js`),
      import(`https://www.gstatic.com/firebasejs/${FIREBASE_VERSION}/firebase-firestore.js`),
      import(`https://www.gstatic.com/firebasejs/${FIREBASE_VERSION}/firebase-auth.js`)
    ]);
    const app = appMod.initializeApp(cfg);
    const db = dbMod.getFirestore(app);
    const auth = authMod.getAuth(app);
    await authMod.signInAnonymously(auth);
    state.db = db;
    state.modules = { ...dbMod, ...appMod };
    const { collection, doc, onSnapshot } = dbMod;
    const watchers = [
      ["students", collection(db,"students"), snap => { state.students = snap.docs.map(d=>({ ...d.data(), _doc_id:d.id })); render(); }],
      ["check_ins", collection(db,"check_ins"), snap => { state.checkIns = snap.docs.map(d=>({ ...d.data(), _doc_id:d.id })); render(); }],
      ["sessions", collection(db,"sessions"), snap => { state.sessions = snap.docs.map(d=>({ ...d.data(), _doc_id:d.id })); render(); }],
      ["camera_events", collection(db,"camera_events"), snap => { state.events = snap.docs.map(d=>({ ...d.data(), _doc_id:d.id })); render(); }]
    ];
    watchers.forEach(([name, ref, next]) => onSnapshot(ref, snap => { next(snap); setConnected(true,"Firebase connected"); }, err => {
      console.error(`${name} listener failed`, err);
      setConnected(false,"Firebase read error");
      notice(`${name} read failed: ${err.message}`, "error");
    }));
    onSnapshot(doc(db,"session_status","current_session"), snap => { state.sessionStatus = snap.exists() ? snap.data() : null; render(); }, err => console.warn("Session status unavailable:",err.message));
    onSnapshot(doc(db,"camera_status","current_status"), snap => { state.cameraStatus = snap.exists() ? snap.data() : null; render(); }, err => console.warn("Camera status unavailable:",err.message));
  } catch (err) {
    console.error("Firebase initialization failed:", err);
    setConnected(false,"Firebase connection failed");
    notice(`Firebase initialization failed: ${err.message}`, "error");
  }
}
async function saveStudent(event) {
  event.preventDefault();
  if (!state.db || !state.modules) return notice("Firebase is not connected. Student was not saved.", "error");
  const id = $("studentId").value.trim().toUpperCase();
  const name = $("studentName").value.trim();
  const uid = $("cardUid").value.trim().replace(/\s+/g,"").toUpperCase();
  if (!id || !name) return notice("Student ID and name are required.", "error");
  if (uid && state.students.some(s => s.active !== false && (s.card_uid||"").replace(/\s+/g,"").toUpperCase() === uid && s.student_id !== id)) return notice("That RFID UID is already assigned to another active student.", "error");
  const { doc, setDoc, serverTimestamp } = state.modules;
  const record = { student_id:id, name, card_uid:uid, active:true, updated_at:serverTimestamp() };
  const button = $("saveStudentBtn");
  button.disabled = true; button.textContent = "Saving…";
  try {
    await setDoc(doc(state.db,"students",id), record, { merge:true });
    $("studentDialog").close(); $("studentForm").reset();
    notice(`Student ${id} saved successfully to Firestore.`, "success");
  } catch (err) {
    console.error("Student save failed:",err);
    notice(`Student was NOT saved: ${err.message}`, "error");
  } finally {
    button.disabled = false; button.textContent = "Save student";
  }
}

async function createSession(event) {
  event.preventDefault();

  if (!state.db || !state.modules) {
    return notice("Firebase is not connected. Session was not saved.", "error");
  }

  const name = $("sessionName").value.trim();

  if (!name) {
    return notice("Enter a session name.", "error");
  }

  const {
    collection,
    addDoc,
    doc,
    setDoc,
    serverTimestamp
  } = state.modules;

  try {
    // 1. Create the session shown on the dashboard.
    const sessionRef = await addDoc(
      collection(state.db, "sessions"),
      {
        name,
        status: "active",
        started_at: serverTimestamp()
      }
    );

    // 2. Update the status document checked by Python.
    await setDoc(
      doc(state.db, "session_status", "current_session"),
      {
        session_active: true,
        session_name: name,
        session_id: sessionRef.id,
        started_at: serverTimestamp()
      },
      { merge: true }
    );

    $("sessionDialog").close();
    $("sessionForm").reset();

    notice("Session started successfully.", "success");
  } catch (err) {
    console.error("Session start failed:", err);
    notice(`Session start failed: ${err.message}`, "error");
  }
}

async function endSession(sessionId) {
  if (!state.db || !state.modules) {
    return notice("Firebase is not connected.", "error");
  }

  const session = state.sessions.find(s => s._doc_id === sessionId);

  if (!session || session.status !== "active") {
    return notice("This session is no longer active.", "error");
  }

  if (!window.confirm(`End session "${session.name || "Unnamed session"}"?`)) {
    return;
  }

  const { doc, updateDoc, serverTimestamp } = state.modules;

  try {
    // End the selected dashboard session.
    await updateDoc(doc(state.db, "sessions", sessionId), {
      status: "ended",
      ended_at: serverTimestamp()
    });

    // Deactivate Python's current session only when IDs match.
    if (state.sessionStatus?.session_id === sessionId) {
      await updateDoc(
        doc(state.db, "session_status", "current_session"),
        {
          session_active: false,
          ended_at: serverTimestamp()
        }
      );
    }

    notice("Session ended successfully.", "success");
  } catch (err) {
    console.error("Session end failed:", err);
    notice(`Could not end session: ${err.message}`, "error");
  }
}


function wireUI() {
  document.querySelectorAll(".nav").forEach(b =>
    b.addEventListener("click", () => showPage(b.dataset.page))
  );

  document.querySelectorAll("[data-goto]").forEach(b =>
    b.addEventListener("click", () => showPage(b.dataset.goto))
  );

  $("addStudentBtn").addEventListener("click", () =>
    state.db
      ? $("studentDialog").showModal()
      : notice("Connect Firebase before adding a student.", "error")
  );

  $("closeStudentDialog").onclick =
    $("cancelStudent").onclick = () => $("studentDialog").close();

  $("studentForm").addEventListener("submit", saveStudent);

  $("startSessionBtn").addEventListener("click", () =>
    state.db
      ? $("sessionDialog").showModal()
      : notice("Connect Firebase before starting a session.", "error")
  );

  $("closeSessionDialog").onclick =
    $("cancelSession").onclick = () => $("sessionDialog").close();

  $("sessionForm").addEventListener("submit", createSession);

  $("attendanceSearch").addEventListener("input", render);

  $("refreshBtn").addEventListener("click", () => {
    render();
    notice("Displayed data refreshed from the latest Firebase snapshots.");
  });

  // Handle End Session buttons.
  $("sessionsTable").addEventListener("click", event => {
    const button = event.target.closest("[data-end-session]");
    if (button) {
      endSession(button.dataset.endSession);
    }
  });

  document.querySelectorAll("form").forEach(f =>
    f.addEventListener("keydown", e => {
      if (e.key === "Enter" && e.target.tagName === "INPUT") {
        // Allow normal form submit.
      }
    })
  );
}

$("clock").textContent = new Date().toLocaleString("en-IN");

setInterval(() => {
  $("clock").textContent = new Date().toLocaleString("en-IN");
}, 1000);

wireUI();
initFirebase();

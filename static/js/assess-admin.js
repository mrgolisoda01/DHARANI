/* ============================================================
   assess-admin.js — Admin Assessment management (Delivery 3)
   Loaded on the admin page. Adds the Assessments panel.
   ============================================================ */

let ASSESSMENTS = [];
let ROLE_CHOICES = [];

const $a = (id) => document.getElementById(id);

async function apiA(url, body){
  const opt = { method: body ? "POST" : "GET", headers:{ "Content-Type":"application/json" } };
  if(body) opt.body = JSON.stringify(body);
  const res = await fetch(url, opt);
  return res.json();
}

function toastA(msg){
  const t = document.getElementById("toast");
  if(!t){ alert(msg); return; }
  t.textContent = msg; t.classList.add("show");
  setTimeout(()=>t.classList.remove("show"), 3000);
}

async function loadAssessments(){
  const d = await apiA("/api/admin/assessments");
  if(!d.ok) return;
  ASSESSMENTS = d.assessments || [];
  ROLE_CHOICES = d.role_choices || [];
  renderAssessments();
  buildRoleChecks();
}

function buildRoleChecks(){
  const box = $a("roleChecks");
  if(!box) return;
  box.innerHTML = ROLE_CHOICES.map(r=>
    `<label style="display:inline-flex;align-items:center;gap:5px;margin:3px 10px 3px 0;font-size:13px">
       <input type="checkbox" class="roleck" value="${r}" style="width:auto"> ${r}
     </label>`
  ).join("");
}

function renderAssessments(){
  const box = $a("assessList");
  if(!box) return;
  if(ASSESSMENTS.length === 0){
    box.innerHTML = '<div class="empty">No assessments yet. Create one above.</div>';
    return;
  }

  // one assessment card (reused inside each role group)
  function cardHtml(a){
    const timer = a.time_limit > 0 ? a.time_limit + " min" : "Untimed";
    const status = a.active
      ? '<span class="pill p-approved">Active</span>'
      : '<span class="pill p-pending">Paused</span>';
    return `<div style="border:1px solid var(--mg-line);border-radius:10px;padding:14px;margin-bottom:10px;background:#fff">
      <div style="display:flex;justify-content:space-between;align-items:start;gap:10px;flex-wrap:wrap">
        <div>
          <div style="font-weight:700;font-size:15px">${escA(a.title)} ${status}</div>
          <div style="font-size:12px;color:var(--mg-muted);margin-top:3px">${escA(a.description||"")}</div>
          <div style="font-size:12px;color:var(--mg-muted);margin-top:6px">
            For: <b>${escA(a.roles)}</b> · Pool: <b>${a.question_count}</b> Qs · Each learner gets: <b>${a.num_questions}</b> ·
            Pass: <b>${a.pass_percent}%</b> · ${timer} · Attempts: <b>${a.attempt_count}</b>
          </div>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button class="btn" onclick="openEditAssess(${a.id})" style="color:var(--mg-blue)">Edit</button>
          <button class="btn" onclick="viewResults(${a.id},'${escA(a.title)}')">Results</button>
          <button class="btn" onclick="toggleAssess(${a.id})">${a.active?"Pause":"Activate"}</button>
          <button class="btn" onclick="deleteAssess(${a.id})" style="color:var(--mg-red)">Delete</button>
        </div>
      </div>
    </div>`;
  }

  // decide which group an assessment belongs to
  function groupOf(a){
    const r = (a.roles || "all").toLowerCase();
    if(r === "all" || r.trim() === "" || r.split(",").length >= 5) return "Induction / All Roles";
    // otherwise use the first role listed as its group
    const first = r.split(",")[0].trim();
    const nice = { "bde":"BDE","bdm":"BDM","state head":"State Head","rsm":"RSM","nsm":"NSM",
                   "corporate":"Corporate","back office":"Back Office" };
    return nice[first] || (first.charAt(0).toUpperCase()+first.slice(1));
  }

  // group them
  const groups = {};
  ASSESSMENTS.forEach(a=>{
    const g = groupOf(a);
    (groups[g] = groups[g] || []).push(a);
  });

  // fixed display order; any extra groups appended after
  const order = ["Induction / All Roles","BDE","BDM","State Head","RSM","NSM","Corporate","Back Office"];
  const seen = {};
  let html = "";
  let folderIndex = 0;
  function section(name){
    if(!groups[name] || seen[name]) return;
    seen[name] = true;
    const fid = "afold_" + (folderIndex++);
    // all folders start CLOSED
    html += `<div style="margin:0 0 10px">
      <div onclick="toggleFolder('${fid}')" style="display:flex;align-items:center;gap:8px;cursor:pointer;padding:11px 14px;background:#eaf7fe;border-radius:8px;user-select:none;transition:background .15s" onmouseover="this.style.background='#daf0fc'" onmouseout="this.style.background='#eaf7fe'">
        <span id="${fid}_ic" style="font-size:16px">📁</span>
        <b style="font-size:14px;color:var(--mg-blue);flex:1">${name}</b>
        <span style="font-size:12px;color:var(--mg-muted)">(${groups[name].length})</span>
        <span id="${fid}_ar" style="font-size:12px;color:var(--mg-blue);transition:transform .2s">▶</span>
      </div>
      <div id="${fid}" style="max-height:0;overflow:hidden;transition:max-height .3s ease;margin-top:0">
        <div style="padding-top:10px">${groups[name].map(cardHtml).join("")}</div>
      </div>
    </div>`;
  }
  order.forEach(section);
  Object.keys(groups).forEach(section);

  box.innerHTML = html;
}

// open/close a folder smoothly (shared by Assessments + Training)
function toggleFolder(fid){
  const panel = document.getElementById(fid);
  const icon = document.getElementById(fid + "_ic");
  const arrow = document.getElementById(fid + "_ar");
  if(!panel) return;
  const isOpen = panel.dataset.open === "1";
  if(isOpen){
    panel.style.maxHeight = "0";
    panel.dataset.open = "";
    if(icon) icon.textContent = "📁";
    if(arrow) arrow.style.transform = "rotate(0deg)";
  } else {
    panel.style.maxHeight = panel.scrollHeight + "px";
    panel.dataset.open = "1";
    if(icon) icon.textContent = "📂";
    if(arrow) arrow.style.transform = "rotate(90deg)";
  }
}

function escA(s){ return String(s||"").replace(/[&<>"']/g, c=>({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c])); }

/* ---------- Multi-language assessments ---------- */
// code -> short label shown on tabs/badges
const ASSESS_LANGS = [
  {code:"ta", label:"தமிழ்"},
  {code:"te", label:"తెలుగు"},
  {code:"hi", label:"हिन्दी"},
  {code:"kn", label:"ಕನ್ನಡ"}
];
// how "translated" is a question? returns 'none' | 'partial' | 'full'
function trCoverage(q){
  let have=0, need=0;
  ASSESS_LANGS.forEach(L=>{
    need++;
    if((q["q_"+L.code]||"").trim()) have++;
  });
  if(have===0) return "none";
  return have>=need ? "full" : "partial";
}
function trBadge(q){
  const st = (q.tr_status||"none");
  const cov = trCoverage(q);
  if(st==="approved" && cov==="full")
    return '<span style="font-size:11px;background:#e1f5ee;color:#0a7d4f;border-radius:10px;padding:1px 8px">✓ Translated</span>';
  if(st==="approved")
    return '<span style="font-size:11px;background:#e1f5ee;color:#0a7d4f;border-radius:10px;padding:1px 8px">✓ Approved (partial)</span>';
  if(cov!=="none")
    return '<span style="font-size:11px;background:#fff3d6;color:#9a6b00;border-radius:10px;padding:1px 8px">⚠ Draft — review</span>';
  return '<span style="font-size:11px;background:#eef2f5;color:#777;border-radius:10px;padding:1px 8px">EN only</span>';
}
// Auto-draft EVERY question in this assessment into all 4 languages.
// Small helper to show a status line inside the Regional-languages panel.
function trStatus(html, color){
  const el = document.getElementById("eaTrStatus");
  if(el){ el.style.color = color || "#20516f"; el.innerHTML = html; }
}

// Check whether the translation key actually works — runs ONE sample and shows
// the real result or the exact reason it failed.
async function testTranslationKey(){
  trStatus("⏳ Testing translation… please wait.", "#20516f");
  let r;
  try{ r = await (await fetch("/api/admin/translate-selftest", {method:"POST"})).json(); }
  catch(e){ trStatus("✗ Could not reach the server.", "#b3261e"); return; }
  if(r.working){
    trStatus("✅ <b>Working!</b> &nbsp; EN: \""+escA(r.sample_en)+"\" &nbsp;→&nbsp; <b>"+escA(r.sample_out)+"</b><br><span style='color:#0a7d4f'>You can now Auto-draft all questions.</span>", "#0a7d4f");
  } else {
    trStatus("❌ <b>Not working.</b> Reason: <span style='color:#b3261e'>"+escA(r.reason||"unknown")+"</span>"+
             (r.key_set?"":"<br><b>No GEMINI_API_KEY is set on the server.</b>"), "#b3261e");
  }
}

async function autoDraftAll(){
  if(!EDIT_A) return;
  if(!confirm("Auto-draft Tamil, Telugu, Hindi & Kannada for ALL "+EDIT_A_QS.length+" questions?\n\nThis fills only the EMPTY language boxes (your edited text is kept). It saves as DRAFT — nothing shows to learners until you Approve.\n\nFor a big question bank this can take a few minutes. Please keep this page open until it says 'complete'.")) return;
  const btn = document.getElementById("eaAutoBtn");
  if(btn){ btn.disabled=true; btn.textContent="⏳ Translating… do not close"; }
  trStatus("⏳ <b>Translating all questions…</b> this can take a few minutes for a big bank. Please keep this page open — it is still running, not finished yet.", "#9a6b00");
  let r;
  try{ r = await apiA("/api/admin/translate-assessment", {assessment_id: EDIT_A.id}); }
  catch(e){ r = {ok:false, msg:"Network error during translation."}; }
  if(btn){ btn.disabled=false; btn.textContent="🌐 Auto-draft ALL languages"; }
  if(r.ok){
    trStatus("✅ <b>Auto-draft complete.</b> "+escA(r.msg||"")+" &nbsp;Now review and click <b>Approve all</b>.", "#0a7d4f");
    toastA(r.msg||"Auto-draft done.");
    openEditAssess(EDIT_A.id);
  } else {
    trStatus("❌ <b>Auto-draft failed.</b> "+escA(r.msg||"")+" &nbsp;Click <b>Test translation</b> to see why.", "#b3261e");
    toastA(r.msg||"Auto-draft failed.");
  }
}

// Approve ALL translations in this assessment (every language, every question).
async function approveAllTr(unapprove){
  if(!EDIT_A) return;
  if(!unapprove && !confirm("Approve ALL translations in this assessment?\n\nEvery translated language (Tamil, Telugu, Hindi, Kannada) in every question becomes selectable by learners on the exam.\n\nClick OK to approve everything.")) return;
  trStatus(unapprove?"⏳ Removing approvals…":"⏳ Approving all…", "#20516f");
  const r = await apiA("/api/admin/approve-translation", {assessment_id: EDIT_A.id, all:true, unapprove: !!unapprove});
  if(r.ok){
    trStatus((unapprove?"✅ Approvals removed.":"✅ <b>All translations approved.</b> Learners can now pick their language on this exam."), "#0a7d4f");
    toastA(r.msg); openEditAssess(EDIT_A.id);
  } else { trStatus("❌ "+escA(r.msg||"Failed."), "#b3261e"); toastA(r.msg||"Failed."); }
}

async function createAssessment(){
  const title = $a("asTitle").value.trim();
  const desc = $a("asDesc").value.trim();
  const csv = $a("asCsv").value;
  const num = $a("asNum").value;
  const pass = $a("asPass").value;
  const timed = $a("asTimed").checked;
  const tlimit = timed ? ($a("asTime").value || 0) : 0;

  const checked = Array.from(document.querySelectorAll(".roleck:checked")).map(c=>c.value);
  const roles = checked.length ? checked.join(",") : "all";

  if(!title){ toastA("Give the assessment a title."); return; }
  if(!csv.trim()){ toastA("Paste your question CSV."); return; }

  const r = await apiA("/api/admin/create-assessment", {
    title, description: desc, roles,
    num_questions: num, pass_percent: pass, time_limit: tlimit, csv
  });
  if(r.ok){
    let m = r.msg;
    if(r.errors && r.errors.length) m += " — " + r.errors.length + " row(s) skipped";
    toastA(m);
    // clear form
    $a("asTitle").value=""; $a("asDesc").value=""; $a("asCsv").value="";
    document.querySelectorAll(".roleck:checked").forEach(c=>c.checked=false);
    loadAssessments();
  } else {
    let m = r.msg || "Could not create.";
    if(r.errors && r.errors.length) m += "\n" + r.errors.slice(0,5).join("\n");
    toastA(m);
  }
}

async function toggleAssess(id){
  const r = await apiA("/api/admin/toggle-assessment", { id });
  if(r.ok){ toastA(r.active?"Activated":"Paused"); loadAssessments(); }
}
async function deleteAssess(id){
  if(!confirm("Delete this assessment, its questions, and all results? This cannot be undone.")) return;
  const r = await apiA("/api/admin/delete-assessment", { id });
  if(r.ok){ toastA("Deleted."); loadAssessments(); }
}

async function viewResults(id, title){
  const d = await apiA("/api/admin/assessment-results?id=" + id);
  if(!d.ok) return;
  const rows = d.results || [];
  window._lastResults = { id, title, rows };
  const box = $a("resultsBox");
  if(rows.length === 0){
    box.innerHTML = `<h3 style="margin-top:0">${escA(title)} — Results</h3><div class="empty">No attempts yet.</div>`;
  } else {
    box.innerHTML =
      `<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
         <h3 style="margin:0">${escA(title)} — Results (${rows.length})</h3>
         <div style="display:flex;gap:6px;flex-wrap:wrap">
           <button class="btn primary" onclick="downloadReport(${id},'xlsx')">⬇ Excel report</button>
           <button class="btn" onclick="downloadReport(${id},'csv')">⬇ Detailed CSV</button>
         </div>
       </div>
       <div style="font-size:12px;color:var(--mg-muted);margin-top:4px">Click "View" to see the answers, or 🗑 to delete a wrong/bogus result (admin only — the learner then shows fresh).</div>
       <div class="tbl-wrap" style="margin-top:10px">
        <table><thead><tr><th>Name</th><th>Emp ID</th><th>Designation</th><th>Score</th><th>Time</th><th>Result</th><th>Date</th><th></th></tr></thead>
        <tbody>` +
        rows.map(x=>`<tr>
          <td>${escA(x.name||"")}</td><td>${escA(x.emp_id)}</td><td>${escA(x.designation||"")}</td>
          <td>${x.percent}% (${x.score}/${x.total})</td>
          <td style="font-size:12px;color:var(--mg-muted)">${fmtMins(x.time_taken)}</td>
          <td>${x.passed?'<span class="pill p-approved">Pass</span>':'<span class="pill p-pending">Fail</span>'}</td>
          <td style="font-size:12px;color:var(--mg-muted)">${fmtA(x.taken_at)}</td>
          <td style="white-space:nowrap">
            <button class="btn" style="padding:3px 10px" onclick="viewAttempt(${x.id})">View</button>
            <button class="btn" style="padding:3px 9px;color:var(--mg-red,#d64531);border-color:var(--mg-red,#d64531)" title="Delete this result" onclick="deleteResult(${x.id}, ${JSON.stringify(x.name||x.emp_id)}, ${JSON.stringify(String(x.emp_id))})">🗑</button>
          </td>
        </tr>`).join("") +
        `</tbody></table></div>`;
  }
  $a("resultsOv").classList.add("show");
}

// Admin-only: delete ONE bad/bogus result straight from the portal.
async function deleteResult(resultId, who, empId){
  const ctx = window._lastResults || {};
  if(!confirm('Delete this result for '+who+'?\n\nThis removes just this one attempt and cannot be undone.')) return;
  const d = await apiA("/api/admin/delete-result", {result_id: resultId});
  if(!d.ok){ toastA(d.msg || "Could not delete."); return; }
  toastA(d.msg || "Result deleted.");
  // refresh the results table for the same assessment
  if(ctx.id){ viewResults(ctx.id, ctx.title); }
  // offer to clear this learner's OTHER attempts for this assessment too, so
  // they're completely fresh (handy when a stub left several junk rows).
  if(ctx.id && empId){
    setTimeout(function(){
      if(confirm('Also clear ALL of '+who+'’s other attempts for this assessment, so they start completely fresh?')){
        apiA("/api/admin/reset-learner-assessment", {assessment_id: ctx.id, emp_id: empId})
          .then(function(r){ toastA((r && r.msg) || "Done."); if(ctx.id) viewResults(ctx.id, ctx.title); });
      }
    }, 150);
  }
}

function fmtMins(sec){
  sec = parseInt(sec||0,10); if(!sec) return "—";
  const m = Math.floor(sec/60), s = sec%60;
  return m ? (m+"m "+s+"s") : (s+"s");
}

// Show ONE person's full question-by-question breakdown
async function viewAttempt(resultId){
  const d = await apiA("/api/admin/attempt-details?result_id=" + resultId);
  if(!d.ok){ toastA(d.msg||"Could not load."); return; }
  const h = d.header, det = d.details||[];
  const rowsHtml = det.map((x,i)=>`
    <div style="border:1px solid var(--mg-line);border-left:4px solid ${x.is_correct?'var(--mg-green)':'var(--mg-red)'};border-radius:8px;padding:10px;margin-bottom:8px;background:${x.is_correct?'#f2fbf7':'#fdf4f4'}">
      <div style="font-size:13px;font-weight:600">Q${i+1}. ${escA(x.question_text)}</div>
      <div style="font-size:12px;margin-top:5px">Their answer: <b style="color:${x.is_correct?'var(--mg-green)':'var(--mg-red)'}">${escA(x.chosen)}</b> ${x.is_correct?'✓':'✗'}</div>
      ${x.is_correct?'':`<div style="font-size:12px;margin-top:2px;color:var(--mg-green)">Correct answer: <b>${escA(x.correct)}</b></div>`}
      ${x.category?`<div style="font-size:11px;color:var(--mg-muted);margin-top:3px">Category: ${escA(x.category)}</div>`:''}
    </div>`).join("");
  $a("attemptBody").innerHTML = `
    <h3 style="margin:0 0 4px">${escA(h.name||h.emp_id)} — ${escA(h.assessment)}</h3>
    <div style="font-size:13px;color:var(--mg-muted);margin-bottom:12px">
      ${escA(h.emp_id)} · ${escA(h.designation||'')} · ${h.taken_at} · Time: ${h.time_taken||'—'}<br>
      Score: <b>${h.score}/${h.total} (${h.percent}%)</b> ·
      <span style="color:${h.passed?'var(--mg-green)':'var(--mg-red)'};font-weight:600">${h.passed?'PASS':'FAIL'}</span>
    </div>
    ${rowsHtml || '<div class="empty">No question details saved for this attempt.</div>'}
    <div style="text-align:right;margin-top:12px"><button class="btn" onclick="closeAttempt()">Close</button></div>`;
  $a("attemptOv").classList.add("show");
}
function closeAttempt(){ $a("attemptOv").classList.remove("show"); }

// Download Excel or detailed CSV straight from the server
function downloadReport(id, kind){
  const url = "/api/admin/results-report." + (kind==="xlsx"?"xlsx":"csv") + "?id=" + id;
  window.location.href = url;
}

function fmtA(iso){ if(!iso) return ""; try{ return new Date(iso+(iso.endsWith("Z")?"":"Z")).toLocaleString(); }catch(e){ return iso; } }

function exportResults(){
  const data = window._lastResults;
  if(!data) return;
  let csv = "Name,Emp ID,Designation,Score %,Correct,Total,Result,Date\n";
  data.rows.forEach(x=>{
    csv += `"${(x.name||"").replace(/"/g,'""')}","${x.emp_id}","${(x.designation||"").replace(/"/g,'""')}",${x.percent},${x.score},${x.total},${x.passed?"Pass":"Fail"},"${fmtA(x.taken_at)}"\n`;
  });
  const blob = new Blob([csv], {type:"text/csv"});
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = (data.title||"results").replace(/[^a-z0-9]/gi,"_") + ".csv";
  a.click(); URL.revokeObjectURL(url);
}

/* timer toggle show/hide */
function onTimedToggle(){
  const wrap = $a("asTimeWrap");
  if(wrap) wrap.style.display = $a("asTimed").checked ? "block" : "none";
}

/* ============================================================
   EDIT an assessment — settings + questions
   ============================================================ */
let EDIT_A = null;        // current assessment being edited
let EDIT_A_QS = [];       // its questions

async function openEditAssess(id){
  const r = await (await fetch("/api/admin/assessment-detail?id="+id)).json();
  if(!r.ok){ toastA("Could not load."); return; }
  EDIT_A = r.assessment; EDIT_A_QS = r.questions;
  A_ROLES = r.role_choices || A_ROLES;
  renderEditScreen();
  fillLinkedModuleDropdown();
  $a("editAssessOv").classList.add("show");
}

// populate the "Linked training module" dropdown with live training modules
let LINK_MODS = null;
async function fillLinkedModuleDropdown(){
  const sel = $a("eaLinkedModule");
  if(!sel) return;
  try{
    if(LINK_MODS === null){
      const d = await (await fetch("/api/admin/training-modules-list")).json();
      LINK_MODS = (d && d.ok && d.modules) ? d.modules : [];
    }
  }catch(e){ LINK_MODS = []; }
  const cur = (EDIT_A && EDIT_A.linked_module_id != null) ? String(EDIT_A.linked_module_id) : "";
  sel.innerHTML = '<option value="">— none (not linked) —</option>' +
    LINK_MODS.map(m => '<option value="'+m.id+'"'+(String(m.id)===cur?' selected':'')+'>'+escAttr(m.title)+'</option>').join("");
}

// Build the HTML for a list of question rows. Each row keeps its ORIGINAL
// number (its position in the full EDIT_A_QS list) so "Q3" stays "Q3" even
// when the list is filtered by the search box.
// one question card
function oneQCardHtml(q){
  const i = EDIT_A_QS.indexOf(q);           // original index -> stable Q number
  const n = (i >= 0 ? i : 0) + 1;
  return `
    <div style="border:1px solid var(--mg-line);border-radius:8px;padding:10px;margin-bottom:8px;background:#fafdff">
      <div style="display:flex;justify-content:space-between;gap:8px">
        <div style="font-size:13px"><b>Q${n}.</b> ${escA(q.question)}</div>
        <div style="white-space:nowrap">
          <button class="btn" style="padding:3px 8px" onclick="editOneQ(${q.id})">Edit</button>
          <button class="btn" style="padding:3px 8px;color:var(--mg-red)" onclick="delOneQ(${q.id})">✕</button>
        </div>
      </div>
      <div style="font-size:12px;color:var(--mg-muted);margin-top:4px">
        A) ${escA(q.opt_a)} &nbsp; B) ${escA(q.opt_b)} ${q.opt_c?"&nbsp; C) "+escA(q.opt_c):""} ${q.opt_d?"&nbsp; D) "+escA(q.opt_d):""}
        &nbsp; · <b style="color:var(--mg-green)">Ans: ${q.correct}</b>
      </div>
      <div style="margin-top:6px">${trBadge(q)}</div>
    </div>`;
}

// flat list (used while searching — a filtered view doesn't need folders)
function questionRowsHtml(list){
  if(!list || !list.length) return '<div class="empty" style="font-size:12.5px">No questions match your search.</div>';
  return list.map(oneQCardHtml).join("");
}

// grouped-by-category collapsible view (used when NOT searching), so a 60–90
// question bank is a short list of category rows (arrow on the RIGHT) you tap
// open — on top of the search box above.
window.QBANK_OPEN = window.QBANK_OPEN || {};
window.__qbankToggle = function(key){
  window.QBANK_OPEN[key] = !window.QBANK_OPEN[key];
  const box = document.getElementById("eaQList");
  if(box) box.innerHTML = questionGroupedHtml(EDIT_A_QS);
};
function questionGroupedHtml(list){
  if(!list || !list.length) return '<div class="empty">No questions yet.</div>';
  const groups = {};
  list.forEach(q=>{
    const cat = (q.category && String(q.category).trim()) ? String(q.category).trim() : "Uncategorised";
    (groups[cat] = groups[cat] || []).push(q);
  });
  const cats = Object.keys(groups).sort((a,b)=>groups[b].length - groups[a].length);
  // if everything is in one bucket, folders add no value — show the flat list
  if(cats.length <= 1) return questionRowsHtml(list);
  return cats.map(cat=>{
    const open = !!window.QBANK_OPEN[cat];
    const safe = cat.replace(/\\/g,"\\\\").replace(/'/g,"\\'");
    return `<div style="border:1px solid var(--mg-line);border-radius:8px;margin-bottom:8px;overflow:hidden">
      <div onclick="window.__qbankToggle('${safe}')" style="display:flex;align-items:center;gap:8px;cursor:pointer;user-select:none;padding:10px 12px;background:#eaf7fe">
        <b style="font-size:13px;color:var(--mg-blue);flex:1;min-width:0">${escA(cat)}</b>
        <span style="font-size:12px;color:var(--mg-muted)">${groups[cat].length} Qs</span>
        <span style="font-size:14px;color:var(--mg-blue)">${open ? "▾" : "▸"}</span>
      </div>
      ${open ? '<div style="padding:10px 12px 2px">' + groups[cat].map(oneQCardHtml).join("") + '</div>' : ''}
    </div>`;
  }).join("");
}

// Live-filter the question list as the admin types. Matches the question
// text, any option, the correct letter, or the category.
function filterQuestions(){
  const inp = $a("eaQSearch");
  const listBox = $a("eaQList");
  const countEl = $a("eaQCount");
  if(!inp || !listBox) return;
  const q = inp.value.toLowerCase().trim();
  if(q){
    // searching -> flat filtered list
    const list = EDIT_A_QS.filter(x=>{
      const hay = [(x.question||""), (x.opt_a||""), (x.opt_b||""), (x.opt_c||""),
                   (x.opt_d||""), (x.correct||""), (x.category||"")].join(" ").toLowerCase();
      return hay.indexOf(q) >= 0;
    });
    listBox.innerHTML = questionRowsHtml(list);
    if(countEl) countEl.textContent = list.length + " of " + EDIT_A_QS.length;
  } else {
    // empty search -> back to the collapsible category groups
    listBox.innerHTML = questionGroupedHtml(EDIT_A_QS);
    if(countEl) countEl.textContent = String(EDIT_A_QS.length);
  }
}

function renderEditScreen(){
  const a = EDIT_A;
  const roleChecks = A_ROLES.map(role=>{
    const on = (a.roles||"all").toLowerCase().split(",").map(s=>s.trim()).includes(role.toLowerCase());
    return `<label style="display:inline-flex;align-items:center;gap:5px;margin:3px 10px 3px 0;font-size:12px"><input type="checkbox" class="ea-role" value="${role}" ${on?"checked":""} style="width:auto"> ${role}</label>`;
  }).join("");

  // question rows are built by a reusable function so the search box can
  // re-render just the filtered list without rebuilding the whole screen.
  // Default view groups by category (collapsible); searching shows a flat list.
  const qrows = questionGroupedHtml(EDIT_A_QS);

  $a("editAssessBody").innerHTML = `
    <h3 style="margin:0 0 12px">Edit assessment</h3>

    <div style="background:#fff;border:1px solid var(--mg-line);border-radius:10px;padding:14px;margin-bottom:14px">
      <h4 style="margin:0 0 10px;font-size:14px">Settings</h4>
      <div class="fld"><label>Title</label><input id="eaTitle" value="${escAttr(a.title)}"></div>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px">
        <div class="fld"><label>Questions per learner</label><input id="eaNumQ" type="number" value="${a.num_questions}"></div>
        <div class="fld"><label>Pass mark % (min 90)</label><input id="eaPass" type="number" value="${a.pass_percent}"></div>
        <div class="fld"><label>Time limit (min, 0=none)</label><input id="eaTime" type="number" value="${a.time_limit}"></div>
      </div>
      <div class="fld"><label>Who can see this?</label><div>${roleChecks}</div></div>
      <div class="fld"><label>Linked training module <span style="font-weight:400;color:var(--mg-muted)">(so this assessment shows that module's trainer)</span></label>
        <select id="eaLinkedModule"><option value="">— none (not linked) —</option></select>
        <div style="font-size:11px;color:var(--mg-muted);margin-top:3px">Pick the training module this assessment tests. Leave blank for induction / shared assessments.</div>
      </div>
      <div style="text-align:right"><button class="btn primary" onclick="saveAssessSettings()">Save settings</button></div>
    </div>

    <div style="background:#fff;border:1px solid var(--mg-line);border-radius:10px;padding:14px;margin-bottom:14px">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;gap:8px;flex-wrap:wrap">
        <h4 style="margin:0;font-size:14px">Questions (<span id="eaQCount">${EDIT_A_QS.length}</span>)</h4>
        <button class="btn primary" onclick="editOneQ(0)">＋ Add question</button>
      </div>
      <input id="eaQSearch" oninput="filterQuestions()" placeholder="🔍 Search questions (text, options, or category)…"
        style="width:100%;box-sizing:border-box;padding:9px 12px;border:1px solid var(--mg-line);border-radius:8px;font-size:13px;margin-bottom:10px;font-family:inherit">
      <div id="eaQList">${qrows || '<div class="empty">No questions yet.</div>'}</div>
    </div>

    <div style="background:#fff;border:1px solid var(--mg-line);border-radius:10px;padding:14px;margin-bottom:14px">
      <h4 style="margin:0 0 6px;font-size:14px">🌐 Regional languages <span style="font-weight:400;color:var(--mg-muted);font-size:12px">— Tamil · Telugu · Hindi · Kannada</span></h4>
      <p style="font-size:12px;color:var(--mg-muted);margin:0 0 10px">
        Learners can take this assessment in their own language. <b>1)</b> Auto-draft fills all languages (you can also open any question and type/paste your own). <b>2)</b> Review &amp; edit. <b>3)</b> Approve — only approved languages appear to learners. The questions, answers and scoring never change.
      </p>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button class="btn" style="background:#6b4ea8;color:#fff;border:none" onclick="testTranslationKey()">🔎 Test translation</button>
        <button id="eaAutoBtn" class="btn primary" onclick="autoDraftAll()">🌐 Auto-draft ALL languages</button>
        <button class="btn" style="background:#0a7d4f;color:#fff;border:none" onclick="approveAllTr(false)">✓ Approve all</button>
        <button class="btn" onclick="approveAllTr(true)">Unapprove all</button>
      </div>
      <div id="eaTrStatus" style="font-size:12.5px;margin-top:10px;min-height:18px;line-height:1.5"></div>
      <p style="font-size:11px;color:var(--mg-muted);margin:10px 0 0">
        Tip: for the most reliable auto-translation of a large bank, an admin can add a <code>GEMINI_API_KEY</code> on the server. Without it, auto-draft still works but may occasionally skip a line — just open that question and paste the text.
      </p>
    </div>

    <details style="background:#fff;border:1px solid var(--mg-line);border-radius:10px;padding:14px">
      <summary style="cursor:pointer;font-weight:600;font-size:14px">Add / replace questions (paste CSV)</summary>
      <p style="font-size:12px;color:var(--mg-muted);margin:8px 0">Format: question,option_a,option_b,option_c,option_d,correct,category</p>
      <textarea id="eaCsv" rows="6" style="width:100%;font-family:monospace;font-size:12px" placeholder="question,option_a,option_b,option_c,option_d,correct,category"></textarea>
      <label style="display:flex;align-items:center;gap:7px;margin:10px 0;font-size:13px;color:#b4231d;font-weight:600">
        <input type="checkbox" id="eaReplaceAll" style="width:auto">
        Replace ALL existing questions with these (clears the current ${EDIT_A_QS.length} first)
      </label>
      <p style="font-size:11.5px;color:var(--mg-muted);margin:0 0 8px">
        ✓ Safe: this only changes the question pool. The assessment and everyone who already passed (scores &amp; certificates) are <b>kept</b>.
      </p>
      <div style="text-align:right;margin-top:8px"><button class="btn primary" onclick="addQsCsv()">Upload questions</button></div>
    </details>

    <details style="background:#fff;border:1px solid #f0c9c9;border-radius:10px;padding:14px;margin-top:10px">
      <summary style="cursor:pointer;font-weight:600;font-size:14px;color:#b4231d">Danger zone — clear all questions</summary>
      <p style="font-size:12px;color:var(--mg-muted);margin:8px 0">
        Deletes every question in this assessment (currently ${EDIT_A_QS.length}). The assessment itself and all pass records stay.
        Use this to start fresh before pasting a new set above.
      </p>
      <div style="text-align:right"><button class="btn" style="color:#b4231d;border-color:#f0c9c9" onclick="clearAllQs()">Clear all questions</button></div>
    </details>

    <div style="text-align:right;margin-top:14px">
      <button class="btn" onclick="closeEditAssess()">Close</button>
    </div>`;
}

function closeEditAssess(){ $a("editAssessOv").classList.remove("show"); loadAssessments(); }

async function saveAssessSettings(){
  const roles = Array.from(document.querySelectorAll(".ea-role:checked")).map(c=>c.value);
  const body = {
    id: EDIT_A.id,
    title: $a("eaTitle").value.trim(),
    roles: roles.length ? roles.join(",") : "all",
    num_questions: $a("eaNumQ").value,
    pass_percent: $a("eaPass").value,
    time_limit: $a("eaTime").value,
    linked_module_id: ($a("eaLinkedModule") ? $a("eaLinkedModule").value : "")
  };
  const r = await (await fetch("/api/admin/update-assessment",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)})).json();
  if(r.ok){ toastA(r.msg); openEditAssess(EDIT_A.id); } else toastA(r.msg||"Failed.");
}

let Q_EDITING = null;          // the question object open in the modal
let Q_TAB = "en";              // which language tab is active

function editOneQ(qid){
  const q = qid ? EDIT_A_QS.find(x=>x.id===qid) : {question:"",opt_a:"",opt_b:"",opt_c:"",opt_d:"",correct:"A",category:""};
  if(!q) return;
  Q_EDITING = q; Q_TAB = "en";
  renderQModal();
  $a("qModalOv").classList.add("show");
}

function renderQModal(){
  const q = Q_EDITING; if(!q) return;
  const qid = q.id || 0;
  // language tab buttons (EN always; others only when the question already exists)
  const tabs = [{code:"en",label:"English"}].concat(qid ? ASSESS_LANGS : []);
  const tabBtns = tabs.map(t=>{
    const on = (Q_TAB===t.code);
    return `<button onclick="switchQTab('${t.code}')" style="border:1px solid ${on?'var(--mg-blue)':'var(--mg-line)'};background:${on?'var(--mg-blue)':'#fff'};color:${on?'#fff':'#333'};border-radius:7px;padding:5px 11px;font-size:12.5px;cursor:pointer;margin:0 4px 4px 0">${t.label}</button>`;
  }).join("");

  let body;
  if(Q_TAB==="en"){
    body = `
      <div class="fld"><label>Question (English)</label><textarea id="qQ" rows="2" style="width:100%">${escA(q.question)}</textarea></div>
      <div class="fld"><label>Option A</label><input id="qA" value="${escAttr(q.opt_a)}"></div>
      <div class="fld"><label>Option B</label><input id="qB" value="${escAttr(q.opt_b)}"></div>
      <div class="fld"><label>Option C (optional)</label><input id="qC" value="${escAttr(q.opt_c||'')}"></div>
      <div class="fld"><label>Option D (optional)</label><input id="qD" value="${escAttr(q.opt_d||'')}"></div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
        <div class="fld"><label>Correct answer</label>
          <select id="qCorrect"><option value="A">A</option><option value="B">B</option><option value="C">C</option><option value="D">D</option></select></div>
        <div class="fld"><label>Category (optional)</label><input id="qCat" value="${escAttr(q.category||'')}"></div>
      </div>
      <div class="modal-foot">
        <button class="btn" onclick="closeQModal()">Cancel</button>
        <button class="btn primary" onclick="saveOneQ(${qid})">Save question</button>
      </div>`;
  } else {
    const L = Q_TAB;
    const label = (ASSESS_LANGS.find(x=>x.code===L)||{}).label || L;
    // English shown read-only above each box so the translator has the source
    const srcRow = (lbl, en)=> en ? `<div style="font-size:11px;color:#888;margin:-4px 0 3px">EN: ${escA(en)}</div>` : "";
    body = `
      <div style="background:#eaf7fe;border:1px solid #cfe9fb;border-radius:8px;padding:8px 10px;margin-bottom:10px;font-size:12px;color:#20516f">
        Editing the <b>${label}</b> version. The correct answer and scoring come from the English tab and never change here.
        <div style="margin-top:6px"><button class="btn" style="padding:3px 9px;font-size:12px" onclick="autoDraftOne()">🌐 Auto-draft ${label}</button></div>
      </div>
      <div class="fld"><label>Question (${label})</label>${srcRow("Q", q.question)}<textarea id="tQ" rows="2" style="width:100%">${escA(q["q_"+L]||"")}</textarea></div>
      <div class="fld"><label>Option A</label>${srcRow("A", q.opt_a)}<input id="tA" value="${escAttr(q["opt_a_"+L]||"")}"></div>
      <div class="fld"><label>Option B</label>${srcRow("B", q.opt_b)}<input id="tB" value="${escAttr(q["opt_b_"+L]||"")}"></div>
      ${q.opt_c?`<div class="fld"><label>Option C</label>${srcRow("C", q.opt_c)}<input id="tC" value="${escAttr(q["opt_c_"+L]||"")}"></div>`:'<input type="hidden" id="tC" value="">'}
      ${q.opt_d?`<div class="fld"><label>Option D</label>${srcRow("D", q.opt_d)}<input id="tD" value="${escAttr(q["opt_d_"+L]||"")}"></div>`:'<input type="hidden" id="tD" value="">'}
      <div class="modal-foot">
        <button class="btn" onclick="closeQModal()">Cancel</button>
        <button class="btn primary" onclick="saveQTranslation(${qid},'${L}')">Save ${label}</button>
      </div>`;
  }

  $a("qModalBody").innerHTML =
    `<h3 style="margin:0 0 10px">${qid?"Edit question":"Add question"}</h3>` +
    (qid ? `<div style="margin-bottom:10px">${tabBtns}</div>
            <div style="font-size:11.5px;color:#888;margin:-4px 0 10px">Status: ${trBadge(q)} ${qid?`&nbsp;<button class="btn" style="padding:2px 8px;font-size:11px" onclick="approveOneTr(${qid}, ${ (q.tr_status==='approved') })">${q.tr_status==='approved'?'Unapprove':'Approve this question'}</button>`:''}</div>` : "") +
    body;
  if(Q_TAB==="en"){ const sel=$a("qCorrect"); if(sel) sel.value = q.correct || "A"; }
}

function switchQTab(code){ Q_TAB = code; renderQModal(); }
function closeQModal(){ $a("qModalOv").classList.remove("show"); Q_EDITING=null; }

async function saveOneQ(qid){
  const body = {
    assessment_id: EDIT_A.id,
    id: qid || null,
    question: $a("qQ").value.trim(),
    opt_a: $a("qA").value.trim(), opt_b: $a("qB").value.trim(),
    opt_c: $a("qC").value.trim(), opt_d: $a("qD").value.trim(),
    correct: $a("qCorrect").value, category: $a("qCat").value.trim()
  };
  const r = await (await fetch("/api/admin/save-question",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)})).json();
  if(r.ok){ toastA(r.msg); closeQModal(); openEditAssess(EDIT_A.id); } else toastA(r.msg||"Failed.");
}

// Save ONE language's translation for the open question.
async function saveQTranslation(qid, lang){
  const body = {
    question_id: qid, lang: lang,
    q: $a("tQ").value.trim(),
    opt_a: $a("tA").value.trim(), opt_b: $a("tB").value.trim(),
    opt_c: ($a("tC")?$a("tC").value.trim():""), opt_d: ($a("tD")?$a("tD").value.trim():"")
  };
  const r = await apiA("/api/admin/save-question-translation", body);
  if(r.ok){ toastA(r.msg||"Saved."); openEditAssess(EDIT_A.id); closeQModal(); } else toastA(r.msg||"Failed.");
}

// Auto-draft just the open question (all 4 languages), then refresh the modal.
async function autoDraftOne(){
  const q = Q_EDITING; if(!q||!q.id) return;
  const r = await apiA("/api/admin/translate-assessment", {assessment_id: EDIT_A.id, question_id: q.id, overwrite:false});
  if(r.ok){
    toastA(r.msg||"Drafted.");
    // reload the question so the boxes show the new drafts
    const rr = await (await fetch("/api/admin/assessment-detail?id="+EDIT_A.id)).json();
    if(rr.ok){ EDIT_A_QS = rr.questions; Q_EDITING = EDIT_A_QS.find(x=>x.id===q.id)||q; renderQModal(); }
  } else toastA(r.msg||"Failed.");
}

// Approve / unapprove the open question's translations.
async function approveOneTr(qid, isApproved){
  const r = await apiA("/api/admin/approve-translation", {question_id: qid, unapprove: !!isApproved});
  if(r.ok){
    toastA(r.msg);
    const rr = await (await fetch("/api/admin/assessment-detail?id="+EDIT_A.id)).json();
    if(rr.ok){ EDIT_A_QS = rr.questions; Q_EDITING = EDIT_A_QS.find(x=>x.id===qid)||Q_EDITING; renderQModal(); }
  } else toastA(r.msg||"Failed.");
}

async function delOneQ(qid){
  if(!confirm("Remove this question?")) return;
  const r = await (await fetch("/api/admin/delete-question",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id:qid,assessment_id:EDIT_A.id})})).json();
  if(r.ok){ toastA(r.msg||"Removed."); openEditAssess(EDIT_A.id); } else toastA(r.msg||"Failed.");
}

async function addQsCsv(){
  const csv = $a("eaCsv").value.trim();
  if(!csv){ toastA("Paste some CSV first."); return; }
  const replace = !!($a("eaReplaceAll") && $a("eaReplaceAll").checked);
  if(replace){
    if(!confirm("Replace ALL existing questions with the pasted ones?\n\nThe current questions will be deleted first, then the new ones added.\n\n(The assessment and everyone who already passed are kept.)")) return;
  }
  const r = await (await fetch("/api/admin/add-questions-csv",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id:EDIT_A.id,csv,replace})})).json();
  if(r.ok){ toastA(r.msg); openEditAssess(EDIT_A.id); } else toastA(r.msg||"Failed.");
}

async function clearAllQs(){
  if(!confirm("Delete ALL questions in this assessment?\n\nThe assessment itself and all pass records (scores & certificates) are kept — only the questions are removed.\n\nYou can then paste a new set.")) return;
  const typed = prompt("To confirm, type:  CLEAR");
  if((typed||"").trim().toUpperCase() !== "CLEAR"){ toastA("Cancelled — nothing deleted."); return; }
  const r = await (await fetch("/api/admin/clear-questions",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id:EDIT_A.id,confirm:"CLEAR"})})).json();
  if(r.ok){ toastA(r.msg||"All questions cleared."); openEditAssess(EDIT_A.id); } else toastA(r.msg||"Failed.");
}

function escAttr(s){ return String(s||"").replace(/"/g,"&quot;").replace(/</g,"&lt;").replace(/>/g,"&gt;"); }

/* Ensure the attempt-details modal container exists (self-inject, no HTML edit needed) */
(function ensureAttemptModal(){
  if(document.getElementById("attemptOv")) return;
  var ov = document.createElement("div");
  ov.className = "ov"; ov.id = "attemptOv";
  ov.innerHTML = '<div class="modal" style="max-width:640px;max-height:88vh;overflow-y:auto"><div id="attemptBody"></div></div>';
  document.body.appendChild(ov);
})();
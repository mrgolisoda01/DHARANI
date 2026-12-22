/* ============================================================
   assessment.js — Learner assessment experience (Delivery 3)
   ============================================================ */

let CUR = null;          // current assessment {id,title,time_limit,pass_percent,total}
let QUESTIONS = [];      // served questions
let ANSWERS = {};        // { qid: chosen_orig_letter }
let TIMER_INT = null;
let TIME_LEFT = 0;
let LAST_CERT = null;
let QUIZ_START = 0;      // timestamp when the quiz started (for time taken)
let CUR_LANG = 'en';     // language the exam is shown in
let CUR_LANGS = [];      // languages available for this assessment

const $q = (id) => document.getElementById(id);

async function apiQ(url, body){
  const opt = { method: body ? "POST" : "GET", headers:{ "Content-Type":"application/json" } };
  if(body) opt.body = JSON.stringify(body);
  try{
    const res = await fetch(url, opt);
    // If the server returned an error page (not JSON), don't let .json() throw —
    // surface a clean, retryable message instead.
    const ct = res.headers.get("content-type") || "";
    if(!ct.includes("application/json")){
      return { ok:false, msg:"The server is waking up or busy. Please try again in a moment." };
    }
    return await res.json();
  }catch(e){
    return { ok:false, msg:"Network problem — please check your connection and try again." };
  }
}

function esc(s){ return String(s||"").replace(/[&<>"']/g, c=>({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c])); }

/* ---- LIST ---- */
async function loadList(){
  const d = await apiQ("/api/my-assessments");
  const box = $q("assessList");
  if(!d.ok){ box.innerHTML = '<div class="empty">Could not load assessments.</div>'; return; }
  const list = d.assessments || [];
  if(list.length === 0){
    box.innerHTML = '<div class="empty">No assessments are assigned to you yet.</div>';
    return;
  }
  box.innerHTML = list.map(a=>{
    const done = a.passed
      ? '<span class="badge b-pass">Passed ' + (a.best!=null?a.best+'%':'') + '</span>'
      : (a.best!=null ? '<span class="badge b-todo">Best ' + a.best + '% — retry</span>'
                      : '<span class="badge b-todo">Not attempted</span>');
    const timer = a.time_limit > 0 ? a.time_limit + ' min' : 'No time limit';
    return `<div class="card">
      <div style="display:flex;justify-content:space-between;align-items:start;gap:12px;flex-wrap:wrap">
        <div>
          <h3>${esc(a.title)} ${done}</h3>
          <div class="meta">${esc(a.description||'')}</div>
          <div class="meta" style="margin-top:6px">${a.num_questions} questions · Pass mark ${a.pass_percent}% · ${timer}</div>
        </div>
        <button class="btn primary" onclick="startQuiz(${a.id})">${a.passed?'Retake':'Start'}</button>
      </div>
    </div>`;
  }).join("");
}

/* ---- START ---- */
async function startQuiz(id, lang, keepQids){
  const L = lang || 'en';
  let url = "/api/start-assessment?id=" + id + "&lang=" + encodeURIComponent(L);
  if(keepQids && keepQids.length) url += "&qids=" + keepQids.join(",");
  const d = await apiQ(url);
  if(!d.ok){ alert(d.msg || "Could not start."); return; }
  CUR = d.assessment;
  QUESTIONS = d.questions;
  CUR_LANG = d.assessment.lang || L;
  CUR_LANGS = d.assessment.languages || [{code:'en',label:'English'}];
  if(!keepQids){ ANSWERS = {}; }
  QUIZ_START = Date.now();   // record when they started (for time taken)

  $q("quizTitle").textContent = CUR.title;
  renderQuiz();

  // On a language switch we keep the same view and the running timer.
  if(keepQids){
    // re-apply answers already chosen
    Object.keys(ANSWERS).forEach(qid=>{
      const q = QUESTIONS.find(x=>String(x.qid)===String(qid));
      if(q){ q.options.forEach(o=>{ const el=$q("opt-"+qid+"-"+o._orig); if(el) el.classList.toggle("sel", o._orig===ANSWERS[qid]); }); }
    });
    return;
  }

  show("quizView");
  hide("listView"); hide("resultView"); hide("certView");

  // timer
  clearInterval(TIMER_INT);
  if(CUR.time_limit && CUR.time_limit > 0){
    TIME_LEFT = CUR.time_limit * 60;
    updateTimer();
    TIMER_INT = setInterval(()=>{
      TIME_LEFT--;
      updateTimer();
      if(TIME_LEFT <= 0){
        clearInterval(TIMER_INT);
        alert("Time's up! Submitting your answers.");
        submitQuiz();
      }
    }, 1000);
  } else {
    $q("timer").textContent = "No time limit";
  }
}

function updateTimer(){
  const m = Math.floor(TIME_LEFT/60), s = TIME_LEFT%60;
  const t = $q("timer");
  t.textContent = "⏱ " + m + ":" + (s<10?"0":"") + s;
  t.classList.toggle("warn", TIME_LEFT <= 30);
}

function quizLangBar(){
  if(!CUR_LANGS || CUR_LANGS.length<=1) return "";
  const btns = CUR_LANGS.map(l=>{
    const on = (l.code===CUR_LANG);
    return `<button onclick="switchQuizLang('${l.code}')" style="border:1px solid ${on?'#1f5fa9':'#cfd8e0'};background:${on?'#1f5fa9':'#fff'};color:${on?'#fff':'#333'};border-radius:16px;padding:5px 13px;font-size:13px;cursor:pointer;margin:0 5px 5px 0">${esc(l.label)}</button>`;
  }).join("");
  return `<div style="background:#f5fbff;border:1px solid #d9ecf8;border-radius:10px;padding:9px 11px;margin-bottom:12px">
    <div style="font-size:12px;color:#20516f;margin-bottom:5px">🌐 Language / மொழி / భాష / भाषा / ಭಾಷೆ</div><div>${btns}</div></div>`;
}

function switchQuizLang(code){
  if(code===CUR_LANG) return;
  const keep = QUESTIONS.map(q=>q.qid);
  startQuiz(CUR.id, code, keep);
}

function renderQuiz(){
  $q("quizBody").innerHTML = quizLangBar() + QUESTIONS.map((q, i)=>{
    return `<div class="qcard">
      <div class="qnum">Question ${i+1} of ${QUESTIONS.length}</div>
      <div class="qtext">${esc(q.question)}</div>
      ${q.options.map(o=>`
        <label class="opt" id="opt-${q.qid}-${o._orig}" onclick="pick(${q.qid},'${o._orig}')">
          <input type="radio" name="q${q.qid}" ${ANSWERS[q.qid]===o._orig?'checked':''}/>
          <b>${o.key}.</b> ${esc(o.text)}
        </label>`).join("")}
    </div>`;
  }).join("");
  updateProgress();
}

function pick(qid, orig){
  ANSWERS[qid] = orig;
  // refresh selected styling for this question
  QUESTIONS.find(q=>q.qid===qid).options.forEach(o=>{
    const el = $q(`opt-${qid}-${o._orig}`);
    if(el) el.classList.toggle("sel", o._orig===orig);
  });
  updateProgress();
}

function updateProgress(){
  const answered = Object.keys(ANSWERS).length;
  const pct = QUESTIONS.length ? (answered/QUESTIONS.length)*100 : 0;
  $q("progBar").style.width = pct + "%";
}

/* ---- SUBMIT ---- */
async function submitQuiz(){
  clearInterval(TIMER_INT);
  const unanswered = QUESTIONS.length - Object.keys(ANSWERS).length;
  if(unanswered > 0){
    if(!confirm(unanswered + " question(s) not answered. Submit anyway?")){
      // restart timer if still timed and time remains
      if(CUR.time_limit && TIME_LEFT > 0){
        TIMER_INT = setInterval(()=>{ TIME_LEFT--; updateTimer(); if(TIME_LEFT<=0){clearInterval(TIMER_INT);submitQuiz();} },1000);
      }
      return;
    }
  }
  const btn = $q("submitBtn");
  if(btn.dataset.busy === "1"){ return; }   // already submitting — ignore extra clicks
  btn.dataset.busy = "1";
  const oldText = btn.textContent;
  btn.textContent = "Please wait…";
  btn.disabled = true;
  btn.style.opacity = "0.75";
  btn.style.cursor = "wait";

  const timeTaken = QUIZ_START ? Math.round((Date.now() - QUIZ_START) / 1000) : 0;  // seconds
  const d = await apiQ("/api/submit-assessment", { assessment_id: CUR.id, answers: ANSWERS, time_taken: timeTaken, lang: CUR_LANG });

  if(!d.ok){
    // re-enable only on failure so they can retry
    btn.dataset.busy = "";
    btn.textContent = oldText;
    btn.disabled = false;
    btn.style.opacity = "";
    btn.style.cursor = "";
    alert(d.msg || "Submit failed.");
    return;
  }
  showResult(d);   // success — button stays disabled (moved to results screen)
}

function showResult(d){
  hide("quizView"); show("resultView");
  $q("resTitle").textContent = CUR.title;
  $q("resPct").textContent = d.percent + "%";
  $q("resPct").className = "big " + (d.passed ? "pass-c" : "fail-c");
  $q("resMsg").textContent = d.passed ? "Congratulations — you passed!" : "Not passed this time.";
  $q("resDetail").textContent = `You answered ${d.score} of ${d.total} correctly. Pass mark is ${d.pass_percent}%.`;

  const certBtn = $q("viewCertBtn");
  if(d.passed && d.cert){
    LAST_CERT = d.cert;
    certBtn.classList.remove("hidden");
  } else {
    LAST_CERT = null;
    certBtn.classList.add("hidden");
  }
}

function showCert(){
  if(!LAST_CERT) return;
  $q("certName").textContent = LAST_CERT.name;
  $q("certAssessment").textContent = LAST_CERT.assessment;
  $q("certScore").textContent = LAST_CERT.score + "%";
  $q("certDate").textContent = LAST_CERT.date;
  hide("resultView"); show("certView");
}

/* ---- nav ---- */
function backToList(){
  clearInterval(TIMER_INT);
  hide("quizView"); hide("resultView"); hide("certView"); show("listView");
  loadList();
}
function goPortal(){ window.location.href = "/portal"; }

function show(id){ $q(id).classList.remove("hidden"); $q(id).style.display=""; }
function hide(id){ $q(id).classList.add("hidden"); }

/* warn before leaving mid-quiz */
window.addEventListener("beforeunload", (e)=>{
  if($q("quizView") && !$q("quizView").classList.contains("hidden")){
    e.preventDefault(); e.returnValue = "";
  }
});

/* boot */
loadList();

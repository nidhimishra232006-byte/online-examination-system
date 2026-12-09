// Exam engine: navigation, palette, auto-save, countdown timer, auto-submit.
(function () {
  var data = JSON.parse(document.getElementById("exam-data").textContent);
  var questions = data.questions;     // [{id, text, options:{A,B,C,D}}]
  var answers = data.answers;         // {questionId: "A"}  (already-saved answers)
  var current = 0;
  var submitted = false;

  var $ = function (id) { return document.getElementById(id); };
  var form = $("submitForm");

  // ---- Build the question palette once ----
  questions.forEach(function (q, i) {
    var b = document.createElement("button");
    b.type = "button"; b.textContent = i + 1;
    b.onclick = function () { show(i); };
    $("palette").appendChild(b);
  });

  // ---- Show one question ----
  function show(i) {
    current = i;
    var q = questions[i];
    $("qNumber").textContent = "Question " + (i + 1) + " of " + questions.length;
    $("qText").textContent = q.text;
    var box = $("options"); box.innerHTML = "";
    ["A", "B", "C", "D"].forEach(function (key) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "option-btn" + (answers[q.id] === key ? " selected" : "");
      var k = document.createElement("span"); k.className = "key"; k.textContent = key;
      var t = document.createElement("span"); t.textContent = q.options[key];   // textContent = safe from HTML injection
      btn.append(k, t);
      btn.onclick = function () { choose(q.id, key); };
      box.appendChild(btn);
    });
    $("questionArea").classList.remove("q-fade"); void $("questionArea").offsetWidth;
    $("questionArea").classList.add("q-fade");
    $("prevBtn").disabled = i === 0;
    $("nextBtn").disabled = i === questions.length - 1;
    updateStatus();
  }

  // ---- Save the chosen answer on the server ----
  function choose(qid, key) {
    answers[qid] = key;
    show(current);
    fetch(data.saveUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question_id: qid, selected: key })
    }).catch(function () { /* will be re-sent if user changes answer again */ });
  }

  // ---- Palette colours + answered / unanswered counters + progress bar ----
  function updateStatus() {
    var done = 0;
    Array.prototype.forEach.call($("palette").children, function (b, i) {
      var a = answers[questions[i].id] !== undefined;
      if (a) done++;
      b.className = (a ? "answered " : "") + (i === current ? "current" : "");
    });
    $("cAnswered").textContent = done;
    $("cUnanswered").textContent = questions.length - done;
    $("progressText").textContent = done + " answered";
    $("progressBar").style.width = (done * 100 / questions.length) + "%";
  }

  $("prevBtn").onclick = function () { if (current > 0) show(current - 1); };
  $("nextBtn").onclick = function () { if (current < questions.length - 1) show(current + 1); };

  // ---- Submit ----
  function submitNow() { if (!submitted) { submitted = true; form.submit(); } }
  $("submitBtn").onclick = function () {
    var left = questions.length - Object.keys(answers).length;
    var msg = left ? "You still have " + left + " unanswered question(s). Submit anyway?" : "Submit your exam now?";
    if (confirm(msg)) submitNow();
  };

  // ---- Countdown timer (based on seconds remaining sent by the server) ----
  var endTime = Date.now() + data.remaining * 1000;
  function tick() {
    var s = Math.max(0, Math.round((endTime - Date.now()) / 1000));
    var mm = String(Math.floor(s / 60)).padStart(2, "0"), ss = String(s % 60).padStart(2, "0");
    $("timer").textContent = mm + ":" + ss;
    if (s <= 60) $("timerBox").classList.add("danger");
    if (s <= 0) { clearInterval(timer); submitNow(); }   // auto-submit when time is over
  }
  var timer = setInterval(tick, 500); tick();

  show(0);
})();

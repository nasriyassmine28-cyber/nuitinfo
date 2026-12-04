/* THE LAST ARCHIVE // the three cybersecurity challenges */
(() => {
  'use strict';
  const $ = s => document.querySelector(s);
  const letters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';

  const logRows = [
    ['03:11:02', '192.0.2.14', 'LOGIN curator', 'OK', '2 MB'],
    ['03:12:40', '198.51.100.23', 'LOGIN admin', 'FAILED', '0 MB'],
    ['03:13:05', '192.0.2.88', 'BACKUP (scheduled)', 'OK', '840 MB'],
    ['03:14:19', '203.0.113.77', 'LOGIN root', 'FAILED', '0 MB'],
    ['03:14:21', '203.0.113.77', 'LOGIN root', 'FAILED', '0 MB'],
    ['03:14:23', '203.0.113.77', 'LOGIN root', 'FAILED', '0 MB'],
    ['03:15:03', '203.0.113.77', 'LOGIN root', 'OK', '0 MB'],
    ['03:16:10', '198.51.100.23', 'LOGIN admin', 'FAILED', '0 MB'],
    ['03:16:30', '192.0.2.14', 'VIEW exhibit', 'OK', '5 MB'],
    ['03:17:00', '203.0.113.77', 'DELETE 3 records', 'OK', '0 MB']
  ];
  const files = [
    { name: 'discovery_original.arc', header: 'ARC46', time: '02:10', print: '9F3A-C41E-7782' },
    { name: 'discovery_final.arc', header: 'ARC45', time: '01:55', print: '9F3A-C41E-77B2' },
    { name: 'discovery_k7.arc', header: 'ARC46', time: '02:48', print: '9F3A-C41E-77B2' },
    { name: 'discovery_backup.arc', header: 'ARC46', time: '03:19', print: '9F3A-C41E-77B2' }
  ];

  const clean = s => s.trim().replace(/\s+/g, ' ').toLowerCase();
  const puzzles = [
    {
      category: 'SECTOR 01 / CRYPTOGRAPHY', title: 'The Forgotten Memory',
      description: 'An encrypted message was recovered from the damaged archive. Decode it to reveal the access phrase.',
      label: 'DECODE THE MESSAGE', placeholder: 'Enter the decoded phrase...',
      html: `<div class="cipher">PHPRUB LV WKH NHB</div>
        <div class="alphabet" aria-label="Alphabet reference">${[...letters].map(l => `<span>${l}</span>`).join('')}</div>
        <p class="note">Recovered note: “Every letter walked the same number of steps forward. Count them by the hour the intruder struck.”</p>`,
      check: v => clean(v).replace(/[^a-z]/g, '') === 'memoryisthekey',
      hints: ['This is a Caesar cipher: each letter was shifted by a fixed amount.', 'The breach happened at 03:17. Move every letter 3 places back in the alphabet.', 'The first word starts P → M, H → E, P → M.'],
      success: 'Access phrase accepted. The solar energy archive is back.'
    },
    {
      category: 'SECTOR 02 / NETWORK SECURITY', title: 'The Invisible Intruder',
      description: 'The museum network log from the night of the breach survived. Find the source address that forced its way in and removed the records.',
      label: 'ENTER THE INTRUDER’S IP ADDRESS', placeholder: 'e.g. 10.0.0.1',
      html: `<div class="table-wrap" tabindex="0"><table><thead><tr><th>TIME</th><th>SOURCE IP</th><th>ACTION</th><th>RESULT</th><th>DATA</th></tr></thead>
        <tbody>${logRows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
        <p class="note">A large transfer is not always an attack. Follow the sequence of events for each address.</p>`,
      check: v => v.trim() === '203.0.113.77',
      hints: ['Look for an address with repeated failed logins.', 'One address failed several times, then succeeded. A failure alone is not a breach.', 'Which address ran the DELETE command at 03:17?'],
      success: 'Intruder traced and blocked. The network integrity log is restored.'
    },
    {
      category: 'SECTOR 03 / DIGITAL FORENSICS', title: 'The Lost Discovery',
      description: 'Four copies of the missing discovery file were found. Only one is authentic. Compare each copy with the registry entry.',
      label: 'NAME THE AUTHENTIC FILE', placeholder: 'Type a file name or select a file above...',
      html: `<p class="note"><b>REGISTRY ENTRY</b><br>Header: ARC46 · Fingerprint: 9F3A-C41E-77B2 · Last legitimate change: before the 03:17 breach</p>
        <div class="files">${files.map(f => `<button type="button" class="file" data-file="${f.name}" aria-pressed="false"><b>${f.name}</b><span>Header: ${f.header}</span><span>Modified: ${f.time}</span><span>Fingerprint: ${f.print}</span></button>`).join('')}</div>`,
      check: v => clean(v).replace(/\.arc$/, '') === 'discovery_k7',
      hints: ['An authentic copy matches all three registry facts. A convincing file name proves nothing.', 'Compare the fingerprints one character at a time, then check the header.', 'Rule out the copy changed after 03:17. Only one candidate then matches everything.'],
      success: 'Authentic file verified. The original discovery is home.'
    }
  ];

  const input = $('#puzzleAnswer'), submit = $('#submitAnswer'), hintBtn = $('#requestHint');
  const feedback = $('#gameFeedback'), hintOut = $('#hintOutput'), next = $('#nextMission'), cont = $('#continueBtn');
  const tabs = [...document.querySelectorAll('.mission-tab')];
  let state = Archive.load();
  const unlocked = i => i === 0 || state.solved[i - 1];
  const firstOpen = () => { const i = state.solved.indexOf(false); return i < 0 ? 2 : i; };
  let current = firstOpen();

  function renderStatus() {
    const n = state.solved.filter(Boolean).length;
    $('#progressLabel').textContent = `${n} / 3 RECOVERED`;
    $('#progressFill').style.width = `${n / 3 * 100}%`;
    window.ArchiveHUD(n);
    tabs.forEach((t, i) => {
      t.classList.toggle('selected', i === current);
      t.classList.toggle('locked', !unlocked(i));
      t.setAttribute('aria-disabled', String(!unlocked(i)));
      t.querySelector('i').textContent = state.solved[i] ? '✓' : unlocked(i) ? '●' : '◈';
    });
  }
  function renderHints() {
    const p = puzzles[current], n = state.hints[current];
    hintOut.classList.toggle('hidden', n === 0);
    hintOut.innerHTML = p.hints.slice(0, n).map((h, i) => `<p><b>AI NODE // HINT ${i + 1}:</b> ${h}</p>`).join('');
    const spent = n >= p.hints.length;
    hintBtn.disabled = spent || state.solved[current];
    hintBtn.textContent = spent ? 'ALL HINTS SHOWN' : n ? 'ANOTHER HINT ?' : 'REQUEST A HINT ?';
  }
  function showSolved() {
    const done = state.solved[current];
    input.disabled = submit.disabled = done;
    next.classList.toggle('hidden', !done);
    cont.textContent = current < 2 ? 'NEXT SECTOR ↗' : state.solved.every(Boolean) ? 'OPEN RESTORED ARCHIVE ↗' : 'FINISH REMAINING SECTORS ↗';
    if (done) { feedback.textContent = '✓ ' + puzzles[current].success; feedback.className = 'game-feedback ok'; }
  }
  function render() {
    const p = puzzles[current];
    $('#puzzleCategory').textContent = p.category;
    $('#puzzleTitle').textContent = p.title;
    $('#puzzleNumber').textContent = `0${current + 1}`;
    $('#puzzleDescription').textContent = p.description;
    $('#puzzleContent').innerHTML = p.html;
    $('#answerLabel').textContent = p.label;
    input.placeholder = p.placeholder; input.value = '';
    feedback.textContent = ''; feedback.className = 'game-feedback';
    renderStatus(); renderHints(); showSolved();
  }
  function verify() {
    if (state.solved[current]) return;
    feedback.className = 'game-feedback'; void feedback.offsetWidth;
    if (!input.value.trim()) { feedback.textContent = 'Type an answer first.'; feedback.classList.add('bad'); return; }
    if (!puzzles[current].check(input.value)) {
      feedback.textContent = '✕ ACCESS DENIED. That answer does not match. Check the evidence or request a hint.';
      feedback.classList.add('bad'); return;
    }
    state.solved[current] = true; Archive.save(state);
    renderStatus(); renderHints(); showSolved();
    ArchiveFX.surge(1.2);
    const r = next.getBoundingClientRect();
    ArchiveFX.burst(r.left + r.width / 2, Math.min(r.top + r.height / 2, innerHeight - 60));
  }

  submit.addEventListener('click', verify);
  input.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); ArchiveFX.surge(.8); verify(); } });
  hintBtn.addEventListener('click', () => {
    if (state.hints[current] < puzzles[current].hints.length) { state.hints[current]++; Archive.save(state); renderHints(); }
  });
  tabs.forEach((t, i) => t.addEventListener('click', () => {
    if (!unlocked(i)) { feedback.textContent = 'Sector locked. Solve the previous puzzle to unlock it.'; feedback.className = 'game-feedback bad'; return; }
    current = i; render();
  }));
  $('#puzzleContent').addEventListener('click', e => {
    const f = e.target.closest('.file');
    if (!f || state.solved[current]) return;
    document.querySelectorAll('.file').forEach(x => x.setAttribute('aria-pressed', String(x === f)));
    input.value = f.dataset.file;
  });
  cont.addEventListener('click', () => {
    if (state.solved.every(Boolean)) { setTimeout(() => { location.href = 'success.html'; }, 400); return; }
    current = current < 2 ? current + 1 : firstOpen();
    render();
    $('.puzzle-panel').scrollIntoView({ block: 'start' });
  });
  render();
})();

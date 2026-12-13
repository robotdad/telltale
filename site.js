'use strict';
const snippets = {
  download: {context: 'After installing the dependencies in the quickstart:', language: 'SHELL', note: 'Pinned to the verified model revision.', code: 'hf download robotdad/telltale-ettin-400m-v1.1 \\\n  --revision 5961a44acf77031b58b6c84d23c03c241addae63 \\\n  --local-dir local-data/models/telltale-v1.1'},
  run: {context: 'From your installed checkout, with the model downloaded:', language: 'SHELL', note: 'Open http://127.0.0.1:8080 in your browser.', code: 'python -m prose_detector backend api serve \\\n  --model-dir local-data/models/telltale-v1.1 \\\n  --port 8080'},
  agent: {context: 'Copy this task into your coding agent:', language: 'PROMPT', note: 'The runbook includes setup and acceptance checks.', code: 'Set up Telltale from\nhttps://github.com/robotdad/telltale.\n\nFollow docs/AGENT-DEPLOYMENT.md.\nUse the pinned Hugging Face model;\ndo not train or collect data.\nKeep inference local and the\nresearch-use notice visible.'}
};
const tabs = Array.from(document.querySelectorAll('[data-snippet]'));
const code = document.getElementById('code');
const status = document.getElementById('copy-status');
let selected = 'download';
let copyTimer;
function choose(tab) {
  clearTimeout(copyTimer);
  selected = tab.dataset.snippet;
  for (const item of tabs) {const active = item === tab; item.setAttribute('aria-selected', String(active)); item.tabIndex = active ? 0 : -1;}
  code.textContent = snippets[selected].code;
  document.getElementById('code-context').textContent = snippets[selected].context;
  document.getElementById('code-language').textContent = snippets[selected].language;
  document.getElementById('code-panel').setAttribute('aria-labelledby', tab.id);
  document.getElementById('copy-code').textContent = 'Copy';
  status.textContent = snippets[selected].note;
}
for (const tab of tabs) {
  tab.addEventListener('click', () => choose(tab));
  tab.addEventListener('keydown', event => {
    const index = tabs.indexOf(tab);
    let next;
    if (event.key === 'ArrowRight') next = (index + 1) % tabs.length;
    if (event.key === 'ArrowLeft') next = (index + tabs.length - 1) % tabs.length;
    if (event.key === 'Home') next = 0;
    if (event.key === 'End') next = tabs.length - 1;
    if (next !== undefined) {event.preventDefault(); choose(tabs[next]); tabs[next].focus();}
  });
}
document.getElementById('copy-code').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText(snippets[selected].code);
    document.getElementById('copy-code').textContent = 'Copied';
    status.textContent = 'Copied to clipboard.';
    clearTimeout(copyTimer);
    copyTimer = setTimeout(() => {document.getElementById('copy-code').textContent = 'Copy'; status.textContent = snippets[selected].note;}, 2500);
  } catch {status.textContent = 'Select the snippet above and copy it manually.';}
});
const toggle = document.getElementById('evidence-toggle');
toggle.addEventListener('click', () => {
  const show = toggle.getAttribute('aria-pressed') !== 'true';
  toggle.setAttribute('aria-pressed', String(show));
  toggle.textContent = show ? 'Hide highlights' : 'Show highlights';
  document.getElementById('illustration').classList.toggle('no-highlights', !show);
});

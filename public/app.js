const $ = id => document.getElementById(id);
const categories = {
  all: ['すべて', 'Tutti'], art: ['アート・展示', 'Arte e mostre'],
  design: ['建築・インテリア・デザイン', 'Architettura e design'],
  style: ['ファッション・美容', 'Moda e bellezza'], life: ['暮らし・働き方・社会', 'Vita e società'],
  travel: ['食文化・旅行', 'Cibo e viaggi'], cinema: ['映画・エンタメ', 'Cinema e spettacolo'],
  tech: ['テクノロジー・新規ビジネス', 'Tecnologia e imprese'], news: ['政治・経済・時事', 'Politica, economia e attualità']
};
const labels = {
  headline: ['今日のイタリアを、\nひと目から。', 'L’Italia di oggi,\na colpo d’occhio.'],
  intro: ['アート、デザイン、暮らしから時事まで。\nイタリアのニュースを写真から見つける。', 'Arte, design, società e attualità.\nScopri le notizie italiane attraverso le fotografie.'],
  latest: ['最新', 'Ultime'], saved: ['お気に入り', 'Preferiti'], archive: ['アーカイブ', 'Archivio'],
  foryou: ['For You', 'Per te'], more: ['さらに読む', 'Mostra altre notizie'],
  footer: ['記事の出典は各カードに記載。写真は生成したイメージです。', 'Le fonti sono indicate in ogni scheda. Le immagini sono illustrazioni generate.'],
  search: ['キーワードを検索', 'Cerca una parola chiave'], month: ['公開月', 'Mese di pubblicazione'],
  save: ['保存', 'Salva'], unsave: ['保存済み', 'Salvato'], original: ['原文を読む', 'Leggi la fonte'],
  photo: ['記事を開く', 'Apri la notizia'], close: ['閉じる', 'Chiudi'], related: ['関連記事', 'Notizie correlate'],
  listen: ['イタリア語を再生', 'Ascolta in italiano'], speed: ['読み上げ速度', 'Velocità di lettura'], stop: ['停止', 'Interrompi'],
  unavailable: ['この端末ではイタリア語の読み上げを利用できません。', 'La lettura in italiano non è disponibile su questo dispositivo.'],
  audioError: ['読み上げを開始できませんでした。', 'Impossibile avviare la lettura.'],
  miss: ['条件に合う記事がありません。', 'Nessuna notizia corrispondente.'],
  noSaved: ['保存した記事がここに表示されます。', 'Le notizie salvate appariranno qui.'],
  fallback: ['記事一覧を読み込めませんでした。再読み込みしてください。', 'Impossibile caricare le notizie. Ricarica la pagina.'],
  machine: ['RSS抜粋・自動翻訳', 'Estratto RSS'],
  install: ['ホーム画面に追加', 'Aggiungi alla schermata Home']
};
function storage(key, fallback) {
  try { return JSON.parse(localStorage.getItem('ciao:' + key)) ?? fallback; } catch { return fallback; }
}
function persist(key, value) {
  try { localStorage.setItem('ciao:' + key, JSON.stringify(value)); } catch { /* Private storage can be disabled. */ }
}
let language = storage('language', 'ja');
if (!['ja', 'it', 'both'].includes(language)) language = 'ja';
let saved = new Set(storage('saved', []));
let history = storage('history', []);
let rate = storage('rate', 1);
let articles = [], view = 'latest', category = 'all', shown = 24, current = null, failed = false;
let installPrompt;
const dialog = $('story');
const tr = pair => pair[language === 'it' ? 1 : 0];
const t = key => tr(labels[key]);
const normalize = s => s.normalize('NFKC').toLocaleLowerCase();
const dateText = date => new Intl.DateTimeFormat(language === 'it' ? 'it-IT' : 'ja-JP', {
  dateStyle: 'medium', timeZone: 'Europe/Rome'
}).format(new Date(date));
const matches = (a, b) => a.tags.filter(tag => b.tags.includes(tag)).length;
const similar = (a, b) => matches(a, b) * 4 + Number(a.category === b.category);
const title = a => a[language === 'it' ? 'it' : 'ja'].title;
function element(tag, value, className) {
  const node = document.createElement(tag);
  if (value) node.textContent = value;
  if (className) node.className = className;
  return node;
}
function button(value, action) {
  const node = element('button', value);
  node.type = 'button';
  node.addEventListener('click', action);
  return node;
}
function recordView(id) {
  history = [id, ...history.filter(item => item !== id)].slice(0, 200);
  persist('history', history);
}
function original(a) {
  const link = element('a', t('original'));
  link.href = a.url;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  link.addEventListener('click', () => recordView(a.id));
  return link;
}
function saveButton(a) {
  const node = button(saved.has(a.id) ? t('unsave') : t('save'), () => {
    if (saved.has(a.id)) saved.delete(a.id); else saved.add(a.id);
    persist('saved', [...saved]);
    render();
    node.textContent = saved.has(a.id) ? t('unsave') : t('save');
    node.setAttribute('aria-pressed', saved.has(a.id));
    if (!node.isConnected) {
      const replacement = [...$('feed').querySelectorAll('[data-save-id]')].find(item => item.dataset.saveId === a.id);
      (replacement ?? $('views').querySelector('[aria-pressed="true"]')).focus();
    }
  });
  node.dataset.saveId = a.id;
  node.setAttribute('aria-pressed', saved.has(a.id));
  return node;
}
function meta(a) {
  const line = element('p', '', 'meta');
  const time = element('time', dateText(a.date));
  time.dateTime = a.date;
  line.append(element('span', tr(categories[a.category])), time, element('span', a.source));
  if (a.machine) line.append(element('span', t('machine')));
  return line;
}
function appendArticleText(parent, copy, locale, inDialog) {
  const text = inDialog ? (copy.detail || copy.summary) : copy.summary;
  for (const paragraph of text.split('\n\n')) {
    const node = element('p', paragraph, inDialog ? 'story-paragraph' : 'summary');
    node.lang = locale;
    parent.append(node);
  }
}
function textContentFor(a, parent, inDialog) {
  const heading = element(inDialog ? 'h2' : 'h3', '', 'card-title');
  if (inDialog) {
    heading.id = 'story-title';
    heading.textContent = title(a);
  } else heading.append(button(title(a), () => openStory(a)));
  heading.lang = language === 'it' ? 'it' : 'ja';
  parent.append(heading);
  appendArticleText(parent, a[heading.lang], heading.lang, inDialog);
  if (language === 'both') {
    const bilingual = element('div', '', 'secondary');
    bilingual.lang = 'it';
    bilingual.append(element('strong', a.it.title));
    appendArticleText(bilingual, a.it, 'it', inDialog);
    parent.append(bilingual);
  }
}
function card(a, index) {
  const node = element('article', '', 'card');
  const photo = button('', () => openStory(a));
  photo.className = 'photo';
  photo.setAttribute('aria-label', t('photo') + ' ' + title(a));
  photo.dataset.category = a.category;
  photo.style.setProperty('--ratio', [1.25, 1.55, 1.13, 1.5][index % 4]);
  const body = element('div', '', 'card-body');
  body.append(meta(a));
  textContentFor(a, body, false);
  const actions = element('div', '', 'card-tools');
  actions.append(saveButton(a), original(a));
  body.append(actions);
  node.append(photo, body);
  return node;
}
function feed() {
  const tokens = normalize($('search').value).trim().split(/\s+/).filter(Boolean);
  const month = view === 'archive' && $('month').value;
  let result = articles.filter(a => {
    const text = normalize([a.ja.title, a.ja.summary, a.it.title, a.it.summary, a.source,
      ...categories[a.category], ...a.tags].join(' '));
    return (category === 'all' || a.category === category) && (!month || a.date.startsWith(month))
      && (view !== 'saved' || saved.has(a.id)) && tokens.every(token => text.includes(token));
  });
  if (view === 'foryou') {
    const scores = new Map(articles.map(a => [a.id, (saved.has(a.id) ? 4 : 0) + (history.includes(a.id) ? 1 : 0)]));
    const profile = articles.filter(a => scores.get(a.id));
    const ranked = a => profile.reduce((sum, item) => sum + (a.id === item.id ? 0 : similar(a, item) * scores.get(item.id)), 0)
      - (history.includes(a.id) ? 2 : 0);
    result = result.map(a => [a, ranked(a)]).sort((a, b) => b[1] - a[1]).map(([a]) => a);
  }
  return result;
}
function render() {
  const result = feed();
  $('feed-title').textContent = t(view);
  $('month').hidden = view !== 'archive';
  $('count').textContent = failed ? '' : (language === 'it' ? result.length + ' notizie' : result.length + '件');
  $('empty').textContent = failed ? t('fallback') : result.length ? '' : t(view === 'saved' && !saved.size ? 'noSaved' : 'miss');
  document.querySelectorAll('[data-view]').forEach(node => node.setAttribute('aria-pressed', node.dataset.view === view));
  $('more').hidden = result.length <= shown;
  const target = $('feed');
  const width = window.innerWidth;
  const count = width <= 370 ? 1 : width <= 720 ? 2 : width <= 1000 ? 3 : 4;
  const columns = Array.from({ length: count }, () => element('div', '', 'column'));
  // Keep each column independent so card heights do not force extra vertical space.
  result.slice(0, shown).forEach((a, index) => columns[index % count].append(card(a, index)));
  target.replaceChildren(...columns);
}
function renderLanguage() {
  document.documentElement.lang = language === 'it' ? 'it' : 'ja';
  document.querySelectorAll('[data-i]').forEach(node => {
    if (labels[node.dataset.i]) node.textContent = t(node.dataset.i);
  });
  $('search').placeholder = t('search');
  $('search').setAttribute('aria-label', t('search'));
  $('month').setAttribute('aria-label', t('month'));
  $('close-story').setAttribute('aria-label', t('close'));
  $('install').textContent = t('install');
  renderCategories();
  render();
}
function renderCategories() {
  $('categories').replaceChildren(...Object.entries(categories).map(([key, names]) => {
    const node = button(tr(names), () => {
      category = key;
      shown = 24;
      $('categories').querySelectorAll('button').forEach(item => item.setAttribute('aria-pressed', item === node));
      render();
    });
    node.setAttribute('aria-pressed', category === key);
    return node;
  }));
}
function openStory(a) {
  current = a;
  recordView(a.id);
  window.speechSynthesis?.cancel();
  const body = $('story-content');
  body.replaceChildren(meta(a));
  textContentFor(a, body, true);
  const actions = element('div', '', 'controls');
  actions.append(saveButton(a), original(a));
  body.append(actions);
  const controls = element('div', '', 'controls');
  const status = element('p');
  status.setAttribute('role', 'status');
  const synth = window.speechSynthesis;
  const speedLabel = element('label', t('speed') + ' ');
  const speed = element('select');
  for (const value of [.65, .8, 1, 1.15, 1.3]) {
    const option = element('option', value + '×');
    option.value = value;
    speed.append(option);
  }
  speed.value = rate;
  speed.addEventListener('change', () => { rate = Number(speed.value); persist('rate', rate); });
  speedLabel.append(speed);
  const listen = button(t('listen'), () => {
    const voices = synth.getVoices();
    const voice = voices.find(item => /^it[-_]/i.test(item.lang) || item.lang === 'it');
    if (voices.length && !voice) { status.textContent = t('unavailable'); return; }
    const utterance = new SpeechSynthesisUtterance([a.it.title, a.it.detail || a.it.summary].filter(Boolean).join('. '));
    utterance.lang = 'it-IT';
    utterance.rate = rate;
    if (voice) utterance.voice = voice;
    utterance.onerror = event => {
      if (!['interrupted', 'canceled'].includes(event.error)) status.textContent = t('audioError');
    };
    synth.cancel();
    status.textContent = '';
    synth.speak(utterance);
  });
  if (synth && window.SpeechSynthesisUtterance) {
    controls.append(listen, button(t('stop'), () => synth.cancel()), speedLabel);
    body.append(controls);
  } else status.textContent = t('unavailable');
  body.append(status);
  if (a.tags.length) body.append(element('p', a.tags.join(' · '), 'tags'));
  const related = articles.filter(b => a.id !== b.id && similar(a, b))
    .sort((b, c) => similar(a, c) - similar(a, b)).slice(0, 5);
  if (related.length) {
    body.append(element('h3', t('related')));
    const list = element('ul', '', 'related');
    for (const b of related) {
      const entry = element('li');
      entry.append(button(title(b), () => openStory(b)));
      list.append(entry);
    }
    body.append(list);
  }
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
  $('close-story').focus();
}
$('close-story').onclick = () => dialog.close();
dialog.addEventListener('close', () => {
  window.speechSynthesis?.cancel();
  current = null;
  if (view === 'foryou') render();
});
$('language').value = language;
$('language').onchange = event => {
  language = event.target.value;
  persist('language', language);
  renderLanguage();
  if (current) openStory(current);
};
$('views').addEventListener('click', event => {
  if (!event.target.dataset.view) return;
  view = event.target.dataset.view;
  shown = 24;
  render();
});
$('search').oninput = $('month').onchange = () => { shown = 24; render(); };
$('more').onclick = () => { shown += 24; render(); };
for (const width of [370, 720, 1000]) matchMedia('(max-width: ' + width + 'px)').addEventListener('change', render);
window.addEventListener('beforeinstallprompt', event => {
  event.preventDefault();
  installPrompt = event;
  $('install').hidden = false;
});
$('install').onclick = async () => {
  if (!installPrompt) return;
  await installPrompt.prompt();
  installPrompt = null;
  $('install').hidden = true;
};
if ('serviceWorker' in navigator) navigator.serviceWorker.register('./sw.js').catch(console.error);
$('feed').setAttribute('aria-busy', 'true');
renderLanguage();
$('empty').textContent = '';
try {
  const response = await fetch('./articles.json');
  if (!response.ok) throw new Error('HTTP ' + response.status);
  articles = (await response.json()).articles.sort((a, b) => Date.parse(b.date) - Date.parse(a.date));
} catch (error) {
  console.error(error);
  failed = true;
}
$('feed').removeAttribute('aria-busy');
render();

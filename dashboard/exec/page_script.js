
dash.calc('by_dev_period', {
  inputs: ['lots'],
  title: 'מדדים לפי יזם ותקופה',
  description: 'סכומים, חציונים וספירות לכל יזם ולכל היזמים יחד, בכל תקופה ובכל התקופה, והשינוי מהתקופה הקודמת.',
  fn: (lots) => {
    const num = (v) => (v === null || v === undefined || v === '' ? null : Number(v));
    const med = (a) => { const s = a.filter((v) => v !== null && !isNaN(v)).sort((x, y) => x - y); if (!s.length) return null; const i = (s.length - 1) / 2; return (s[Math.floor(i)] + s[Math.ceil(i)]) / 2; };
    const sum = (rs, f) => rs.reduce((s, r) => s + (num(r[f]) || 0), 0);
    const isJ = (r) => r.joint === true || r.joint === 'true';
    const one = (developer, period, all) => {
      const rs = all.filter((r) => !isJ(r)), jr = all.filter(isJ);
      const total = sum(rs, 'total_m'), dev = sum(rs, 'dev_m');
      const withRunner = rs.filter((r) => num(r.runner_up_m) !== null);
      const mk = (m) => sum(rs.filter((r) => r.market === m), 'total_m');
      const byTender = new Map(); rs.forEach((r) => byTender.set(r.tender, (byTender.get(r.tender) || 0) + num(r.total_m)));
      const unitLots = rs.filter((r) => num(r.units) > 0);
      const unitTenders = new Set(unitLots.map((r) => r.tender));
      const unitCost = sum(rs.filter((r) => unitTenders.has(r.tender)), 'total_m');
      const units = sum(unitLots, 'units');
      return {
        key: developer + '|' + period, developer, period, lots: rs.length, tenders: byTender.size,
        win_m: sum(rs, 'win_m'), dev_m: dev, total_m: total,
        dev_share_pct: total ? dev / total * 100 : null,
        joint_lots: jr.length, joint_m: sum(jr, 'total_m'),
        med_vs_app: med(all.map((r) => num(r.vs_appraisal_pct))),
        app_lots: all.filter((r) => num(r.vs_appraisal_pct) !== null).length,
        // the tender behind most of the appraised lots, when one tender decides the median
        app_note: (() => {
          const ap = all.filter((r) => num(r.vs_appraisal_pct) !== null), m = new Map();
          ap.forEach((r) => m.set(r.tender, [...(m.get(r.tender) || []), r]));
          const t = [...m.values()].sort((a, b) => b.length - a.length)[0];
          if (!t || t.length < 2 || t.length * 2 <= ap.length) return null;
          const low = t.every((r) => num(r.appraisal_m) < num(r.dev_m));
          return `${t.length} מהם במכרז ${t[0].tender} ב${t[0].place}${low ? ', שבו השומה נמוכה מהוצאות הפיתוח' : ''}`;
        })(),
        med_gap: med(all.map((r) => num(r.gap_pct))),
        med_bids: med(all.map((r) => num(r.bids))),
        single_bid: rs.filter((r) => num(r.bids) === 1).length,
        single_share_pct: rs.length ? rs.filter((r) => num(r.bids) === 1).length / rs.length * 100 : null,
        left_m: withRunner.reduce((s, r) => s + num(r.win_m) - num(r.runner_up_m), 0),
        places: new Set(rs.map((r) => r.place)).size,
        regions: new Set(rs.map((r) => r.region)).size,
        units, k_per_unit: units ? unitCost / units * 1000 : null,
        free_m: mk('שוק חופשי'), prog_m: mk('מחיר מטרה / למשתכן'), rent_m: mk('דיור להשכרה'),
        prog_share_pct: total ? mk('מחיר מטרה / למשתכן') / total * 100 : null,
        top_tender_share_pct: total ? Math.max(0, ...byTender.values()) / total * 100 : null,
      };
    };
    const devs = [...new Set(lots.map((r) => r.developer))];
    const out = [];
    for (const d of [...devs, 'כל היזמים']) {
      // the group counts a joint lot once, even when two of the seven shared it
      const mine = d === 'כל היזמים' ? [...new Map(lots.map((r) => [r.tender + '|' + r.date + '|' + r.win_m, r])).values()] : lots.filter((r) => r.developer === d);
      for (const p of ['P1', 'P2', 'P3', 'ALL']) out.push(one(d, p, p === 'ALL' ? mine : mine.filter((r) => r.period === p)));
    }
    for (const r of out.filter((x) => x.developer === 'כל היזמים')) {
      const peers = out.filter((x) => x.developer !== 'כל היזמים' && x.period === r.period);
      r.devs_n = peers.length;
      r.devs_active = peers.filter((x) => x.lots > 0).length;
      r.devs_above_app = peers.filter((x) => x.med_vs_app !== null && x.med_vs_app > 0).length;
      r.devs_single = peers.filter((x) => x.single_bid > 0).length;
    }
    const prevOf = { P2: 'P1', P3: 'P2' };
    for (const r of out) {
      const prev = out.find((x) => x.developer === r.developer && x.period === prevOf[r.period]);
      for (const f of ['lots', 'win_m', 'dev_m', 'total_m', 'med_vs_app', 'med_gap', 'med_bids', 'single_bid', 'left_m', 'units', 'prog_share_pct', 'devs_above_app', 'devs_single']) {
        if (!(f in r)) continue;
        r['prev_' + f] = prev ? prev[f] : null;
        r['chg_' + f] = prev && prev[f] !== null && r[f] !== null ? r[f] - prev[f] : null;
      }
      r.chg_pct_total_m = prev && prev.total_m ? (r.total_m / prev.total_m - 1) * 100 : null;
      r.chg_pct_lots = prev && prev.lots ? (r.lots / prev.lots - 1) * 100 : null;
    }
    return out;
  },
});

dash.calc('ranking', {
  inputs: ['by_dev_period'],
  title: 'דירוג עוצמת רכישה (שקלול שלי)',
  description: 'דירוג היזמים בכל אחד משישה מדדים על כל התקופה, וממוצע הדירוגים במשקל שווה.',
  fn: (by_dev_period) => {
    const rows = by_dev_period.filter((r) => r.period === 'ALL' && r.developer !== 'כל היזמים');
    const metrics = [['total_m', -1], ['lots', -1], ['places', -1], ['med_vs_app', 1], ['med_gap', 1], ['med_bids', -1]];
    const out = rows.map((r) => ({ developer: r.developer }));
    for (const [f, dir] of metrics) {
      const sorted = [...rows].sort((a, b) => (a[f] === null) - (b[f] === null) || (a[f] - b[f]) * dir);
      sorted.forEach((r, i) => { const o = out.find((x) => x.developer === r.developer); o['rank_' + f] = i + 1; o['val_' + f] = r[f]; });
    }
    out.forEach((o) => { o.avg_rank = metrics.reduce((s, [f]) => s + o['rank_' + f], 0) / metrics.length; });
    [...out].sort((a, b) => a.avg_rank - b.avg_rank || a.rank_total_m - b.rank_total_m).forEach((o, i) => { o.final_rank = i + 1; });
    return out.sort((a, b) => a.final_rank - b.final_rank);
  },
});

dash.calc('insights', {
  inputs: ['by_dev_period', 'ranking'],
  title: 'קריאה אסטרטגית',
  description: 'שש קביעות מחושבות: עוגן, חציית השומה, כסף על השולחן, הידרדרות, צמיחה במחיר וריכוז. כל אחת מחזירה יזם ומספרים.',
  fn: (by_dev_period, ranking) => {
    const G = 'כל היזמים';
    const at = (p) => by_dev_period.filter((r) => r.period === p && r.developer !== G);
    const row = (d, p) => by_dev_period.find((r) => r.developer === d && r.period === p);
    const f1 = (v) => (Math.round(v * 10) / 10).toLocaleString('he-IL');
    const sg = (v) => '\u202A' + (v > 0 ? '+' : v < 0 ? '−' : '') + f1(Math.abs(v)) + '%\u202C';
    const pts = (v) => '\u202A' + (v > 0 ? '+' : v < 0 ? '−' : '') + f1(Math.abs(v)) + '\u202C נק׳';
    const top = (rs, f, dir = -1) => [...rs].filter((r) => r[f] !== null && r[f] !== undefined).sort((a, b) => (a[f] - b[f]) * dir)[0];
    const out = [];
    const a = ranking[0], aR = a && row(a.developer, 'ALL');
    if (a) out.push({ id: 'anchor', pill: 'עוגן', tone: 'ok', developer: a.developer, value: aR.total_m,
      text: `${a.developer}: מקום ראשון בעוצמת רכישה, ${f1(aR.total_m)} מיליון ₪ ב־${aR.lots} מגרשים, בחציון ${sg(aR.med_vs_app)} מול השומה.`,
      so: 'ממוצע הדירוגים הנמוך ביותר בששת המדדים, על כל התקופה.' });
    const cur = at('P3').filter((r) => r.med_vs_app !== null);
    const over = cur.filter((r) => r.med_vs_app > 0).sort((x, y) => y.med_vs_app - x.med_vs_app);
    if (over.length) out.push({ id: 'breach', pill: 'מעל השומה', tone: 'bad', developer: over[0].developer, value: over.length,
      text: `${over.length} מתוך ${cur.length} שילמו בחציון מעל השומה ב־12 החודשים האחרונים: ${over.map((r) => `${r.developer} ${sg(r.med_vs_app)}`).join(', ')}.`,
      so: `${over.map((r) => `${r.developer}: ${r.app_lots} מגרשים${r.app_note ? `, ${r.app_note}` : ''}`).join('. ')}.${over.some((r) => r.app_lots < 5) ? ' מדגם קטן, לא מעיד על מדיניות מחיר.' : ''}` });
    else { const c = top(cur, 'med_vs_app'); if (c) out.push({ id: 'breach', pill: 'קרוב לשומה', tone: 'warn', developer: c.developer, value: c.med_vs_app,
      text: `אף יזם לא חצה את השומה בחציון ב־12 החודשים האחרונים. הכי קרוב: ${c.developer}, ${sg(c.med_vs_app)} על ${c.lots} מגרשים.`,
      so: 'החציון הגבוה ביותר מול השומה מבין היזמים בתקופה הזאת.' }); }
    const l = top(at('ALL').filter((r) => r.win_m).map((r) => ({ ...r, left_pct: r.left_m / r.win_m * 100 })), 'left_pct');
    if (l) out.push({ id: 'left', pill: 'כסף על השולחן', tone: 'warn', developer: l.developer, value: l.left_m,
      text: `${l.developer} השאיר ${f1(l.left_m)} מיליון ₪ מעל ההצעות השניות, ${f1(l.left_pct)}% מסכום הזכיות שלו.`,
      so: 'השיעור הגבוה ביותר מבין היזמים. הסכום ידוע רק בדיעבד, אחרי פתיחת ההצעות.' });
    // a change of medians is stated only when both periods hold at least 5 appraised lots
    const solid = at('P3').filter((r) => r.chg_med_vs_app !== null && r.app_lots >= 5 && (row(r.developer, 'P2').app_lots || 0) >= 5);
    const d = top(solid, 'chg_med_vs_app');
    if (d && d.chg_med_vs_app > 0) out.push({ id: 'drift', pill: 'התייקרות', tone: 'warn', developer: d.developer, value: d.chg_med_vs_app,
      text: `${d.developer} עבר מ־${sg(d.prev_med_vs_app)} ל־${sg(d.med_vs_app)} מול השומה: ${pts(d.chg_med_vs_app)} בשנה.`,
      so: `העלייה הגדולה ביותר מבין יזמים עם 5 מגרשים לפחות בכל שנה (${row(d.developer, 'P2').app_lots} ואז ${d.app_lots} מגרשים).` });
    const gr = top(solid.filter((r) => r.chg_pct_total_m !== null && r.chg_pct_total_m > 0 && r.chg_med_vs_app > 0)
      .map((r) => ({ ...r, div: r.chg_pct_total_m })), 'div');
    if (gr) out.push({ id: 'growth', pill: 'צמיחה במחיר', tone: 'warn', developer: gr.developer, value: gr.chg_pct_total_m,
      text: `${gr.developer} הגדיל את ההיקף ב־${sg(gr.chg_pct_total_m)}, ובמקביל שילם ${pts(gr.chg_med_vs_app)} יותר מול השומה.`,
      so: 'גם ההיקף וגם המחיר מול השומה עלו לעומת השנה שלפני.' });
    const c = top(at('ALL'), 'top_tender_share_pct');
    if (c) out.push({ id: 'conc', pill: 'ריכוז', tone: c.top_tender_share_pct >= 50 ? 'bad' : 'warn', developer: c.developer, value: c.top_tender_share_pct,
      text: `${c.developer}: ${f1(c.top_tender_share_pct)}% מהיקף הזכיות שלו במכרז אחד, מתוך ${c.tenders} מכרזים.`,
      so: 'השיעור הגבוה ביותר מבין היזמים, על כל התקופה.' });
    return out;
  },
});

dash.calc('terms_by_dev', {
  inputs: ['lots'],
  title: 'תנאי המכרזים לפי יזם',
  description: 'לכל יזם: מספר המכרזים, סוגי המכרז, חציון מחיר הסף מול השומה, חלק המגרשים במכרזים עם מגבלת מגרש אחד למציע, וארבעת המכרזים הגדולים.',
  fn: (lots) => {
    const num = (v) => (v === null || v === undefined || v === '' ? null : Number(v));
    const med = (a) => { const s = a.filter((v) => v !== null).sort((x, y) => x - y); if (!s.length) return null; const i = (s.length - 1) / 2; return (s[Math.floor(i)] + s[Math.ceil(i)]) / 2; };
    const devs = [...new Set(lots.map((r) => r.developer))];
    return devs.map((developer) => {
      const rs = lots.filter((r) => r.developer === developer);
      const t = new Map(); rs.forEach((r) => { const o = t.get(r.tender) || { tender: r.tender, place: r.place, date: r.date, type: r.tender_type, url: r.url, total: 0, lots: 0 }; o.total += num(r.total_m); o.lots += 1; t.set(r.tender, o); });
      const types = new Map(); rs.forEach((r) => types.set(r.tender_type, (types.get(r.tender_type) || 0) + 1));
      return {
        developer, tenders: t.size, lots: rs.length,
        types: [...types].sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k} (${n})`).join(', '),
        med_reserve_pct: med(rs.map((r) => num(r.reserve_of_appraisal_pct))),
        capped_lots: rs.filter((r) => num(r.max_lots_per_bidder) === 1).length,
        dev_m: rs.reduce((s, r) => s + (num(r.dev_m) || 0), 0),
        top: [...t.values()].sort((a, b) => b.total - a.total).slice(0, 4),
      };
    });
  },
});

dash.calc('wide', {
  inputs: ['by_dev_period'],
  title: 'כל המדדים בשלוש תקופות',
  description: 'כל מדד לכל יזם בשלוש התקופות, והשינוי בין 12 החודשים האחרונים לקודמים.',
  fn: (by_dev_period) => {
    const metrics = ['joint_m', 'total_m', 'win_m', 'dev_m', 'lots', 'tenders', 'free_m', 'prog_m', 'rent_m', 'prog_share_pct', 'dev_share_pct', 'med_vs_app', 'k_per_unit', 'units', 'med_gap', 'left_m', 'med_bids', 'single_bid', 'places', 'regions', 'top_tender_share_pct'];
    const devs = [...new Set(by_dev_period.map((r) => r.developer))];
    const out = [];
    for (const metric of metrics) for (const developer of devs) {
      const v = (p) => { const r = by_dev_period.find((x) => x.developer === developer && x.period === p); return r && r[metric] !== undefined ? r[metric] : null; };
      const P1 = v('P1'), P2 = v('P2'), P3 = v('P3');
      out.push({ key: developer + '|' + metric, developer, metric, P1, P2, P3, chg: P2 !== null && P3 !== null ? P3 - P2 : null });
    }
    return out;
  },
});

window.DV = { focus: null };

window.DV.redraw = () => {
  const S = window.DV, G = 'כל היזמים';
  const $ = (id) => document.getElementById(id);
  const nn = (v) => v === null || v === undefined || (typeof v === 'number' && isNaN(v));
  const f1 = (v) => (nn(v) ? 'אין נתון' : (Math.round(v * 10) / 10).toLocaleString('he-IL'));
  const f0 = (v) => (nn(v) ? 'אין נתון' : Math.round(v).toLocaleString('he-IL'));
  const sg = (v) => (nn(v) ? 'אין נתון' : ltr((v > 0 ? '+' : v < 0 ? '−' : '') + f1(Math.abs(v)) + '%'));
  const pts = (v) => (nn(v) ? 'אין נתון' : ltr((v > 0 ? '+' : v < 0 ? '−' : '') + f1(Math.abs(v))) + ' נק׳');
  const pct = (v) => (nn(v) ? 'אין נתון' : f1(v) + '%');
  const mil = (v) => (nn(v) ? 'אין נתון' : f1(v));
  const ltr = (s) => '\u202A' + s + '\u202C';
  // HTML: each LTR embedding becomes an isolated <bdi>, which keeps signs and units in place
  const html = (s) => esc(s).replace(/\u202A/g, '<bdi dir="ltr">').replace(/\u202C/g, '</bdi>');
  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const enc = (v) => String(v).replace(/%/g, '%25').replace(/&/g, '%26').replace(/=/g, '%3D');
  const PL = { P1: '04–10/2024 (חלקי)', P2: '10/2024–10/2025', P3: '10/2025–10/2026', ALL: 'כל התקופה' };

  const B = dash.data('by_dev_period'), R = dash.data('ranking'), I = dash.data('insights'), TB = dash.data('terms_by_dev'), Wd = dash.data('wide'), Lt = dash.data('lots');
  const ok = B.status === 'ok' && Array.isArray(B.data) && B.data.length;
  const failed = ['by_dev_period', 'lots'].some((id) => dash.data(id).status === 'error');
  document.querySelectorAll('.dv .dash-skeleton').forEach((el) => { if (ok || failed) el.classList.remove('dash-skeleton'); });
  const charts = ['map-chart', 'c-win', 'c-mix', 'c-devshare', 'c-vsapp', 'c-unit', 'c-gap', 'c-single', 'c-bids', 'c-all'];
  if (!ok) { charts.forEach((id) => { $(id).innerHTML = failed ? '<div class="fail">Failed to load</div>' : ''; }); return; }

  const rows = B.data;
  const row = (d, p) => rows.find((r) => r.developer === d && r.period === p) || {};
  const devs = rows.filter((r) => r.period === 'ALL' && r.developer !== G).sort((a, b) => b.total_m - a.total_m).map((r) => r.developer);
  const color = (d) => dash.colors[devs.indexOf(d) % dash.colors.length];
  const op = (d, lo = 0.35) => (S.focus && S.focus !== d ? lo : 1);
  const setFocus = (d) => { S.focus = S.focus === d ? null : d; window.DV.redraw(); };
  const C = { old: 'var(--cds-chart-muted)', mid: dash.colors[1], now: dash.colors[0], crit: 'var(--cds-chart-status-critical)' };

  // ---------- header ----------
  if (Lt.status === 'ok') {
    const tn = new Set(Lt.data.map((r) => r.tender)).size;
    $('scope').textContent = `${devs.length} יזמים \u200F·\u200F ${f0(Lt.data.length)} מגרשים \u200F·\u200F ${f0(tn)} מכרזים \u200F·\u200F ועדות 1.4.2024–19.10.2026 \u200F·\u200F מיליוני ₪ \u200F·\u200F מקור: רמ״י`;
  }
  const gN = row(G, 'P3');
  const take = $('takeaway'); take.replaceChildren();
  const sp = (src, field, where, text, bold) => { const e = document.createElement(bold ? 'b' : 'span'); e.dataset.source = src; e.dataset.field = field; if (where) e.dataset.where = where; e.textContent = text; return e; };
  const gw = `developer=${enc(G)}&period=P3`;
  if (R.status === 'ok' && R.data.length) {
    const first = R.data[0], last = R.data[R.data.length - 1];
    take.append(sp('ranking', 'developer', `developer=${enc(first.developer)}`, first.developer, true), ' מוביל את דירוג עוצמת הרכישה, ',
      sp('ranking', 'developer', `developer=${enc(last.developer)}`, last.developer, true), ' סוגר אותו. ');
  }
  take.append('ב־12 החודשים האחרונים ', sp('by_dev_period', 'devs_above_app', gw, f0(gN.devs_above_app), true), ` מתוך ${f0(gN.devs_n)} שילמו בחציון מעל השומה, והקבוצה כולה זכתה ב־`,
    sp('by_dev_period', 'total_m', gw, f1(gN.total_m), true), ' מיליון ₪ כולל פיתוח, ', sp('by_dev_period', 'chg_pct_total_m', gw, ltr(sg(gN.chg_pct_total_m)), true),
    ' מול השנה שלפני, בחציון ', sp('by_dev_period', 'med_vs_app', gw, ltr(sg(gN.med_vs_app)), true), ' מול השומה.');

  const fc = $('focus'); fc.replaceChildren();
  for (const d of [null, ...devs]) {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'chip'; b.setAttribute('aria-pressed', String(S.focus === d));
    if (d) { const i = document.createElement('i'); i.style.background = color(d); b.append(i); }
    b.append(d || 'כל הקבוצה');
    b.addEventListener('click', () => { S.focus = d; window.DV.redraw(); });
    fc.append(b);
  }
  const nav = $('nav');
  if (!nav.childElementCount) for (const [id, l] of [['snapshot', 'תמונת מצב'], ['map', 'מפת תמחור'], ['rank', 'דירוג'], ['scale', 'היקף ותמהיל'], ['price', 'מחיר'], ['comp', 'תחרות'], ['insights', 'קריאה אסטרטגית'], ['terms', 'תנאי מכרזים'], ['all', 'כל הנתונים'], ['method', 'שיטה']]) {
    const b = document.createElement('button'); b.type = 'button'; b.textContent = l;
    b.addEventListener('click', () => { $(id).scrollIntoView({ behavior: 'smooth', block: 'start' }); dash.setLink(id); });
    nav.append(b);
  }

  // ---------- tiles ----------
  const who = S.focus || G, cur = row(who, 'P3'), w = `developer=${enc(who)}&period=P3`;
  $('snap-sub').textContent = `${S.focus || 'כל הקבוצה'} \u200F·\u200F 12 החודשים האחרונים מול 12 החודשים שלפניהם`;
  // [field, label, value format, change text, good direction (+1 up is good, -1 down is good, 0 neutral), prev format]
  const chgPct = (c, p) => (nn(p) || !p ? 'אין נתון' : sg((c / p - 1) * 100));
  const chgAbs = (c, p) => (nn(p) || nn(c) ? 'אין נתון' : ltr((c - p > 0 ? '+' : c - p < 0 ? '−' : '') + f0(Math.abs(c - p))));
  const chgPts = (c, p) => (nn(p) || nn(c) ? 'אין נתון' : pts(c - p));
  const tiles = S.focus ? [
    ['total_m', 'זכיות כולל פיתוח', (v) => `${mil(v)} <small>מ׳ ₪</small>`, chgPct, 0, mil],
    ['lots', 'מגרשים שנזכו', f0, chgAbs, 0, f0],
    ['med_vs_app', 'חציון מול השומה', (v) => ltr(sg(v)), chgPts, -1, sg],
    ['med_gap', 'חציון פער מההצעה השנייה', pct, chgPts, -1, pct],
    ['left_m', 'כסף על השולחן', (v) => `${mil(v)} <small>מ׳ ₪</small>`, chgPct, -1, mil],
    ['single_bid', 'זכיות בהצעה יחידה', f0, chgAbs, 0, f0],
  ] : [
    ['total_m', 'זכיות הקבוצה כולל פיתוח', (v) => `${mil(v)} <small>מ׳ ₪</small>`, chgPct, 0, mil],
    ['lots', 'מגרשים שנזכו', f0, chgAbs, 0, f0],
    ['med_vs_app', 'חציון מול השומה', (v) => ltr(sg(v)), chgPts, -1, sg],
    ['med_gap', 'חציון פער מההצעה השנייה', pct, chgPts, -1, pct],
    ['devs_above_app', 'יזמים מעל השומה בחציון', (v) => `${f0(v)} <small>מתוך ${f0(cur.devs_n)}</small>`, chgAbs, -1, f0],
    ['left_m', 'כסף על השולחן', (v) => `${mil(v)} <small>מ׳ ₪</small>`, chgPct, -1, mil],
  ];
  const kp = $('kpis'); kp.replaceChildren();
  for (const [f, label, fmt, cfmt, good, pfmt] of tiles) {
    const c = cur[f], p = cur['prev_' + f];
    const box = document.createElement('div'); box.className = 'kpi';
    const lb = document.createElement('label'); lb.textContent = label;
    const v = document.createElement('div'); v.className = 'v'; v.dataset.source = 'by_dev_period'; v.dataset.field = f; v.dataset.where = w; v.innerHTML = fmt(c);
    const d = document.createElement('div'); d.className = 'd';
    const ch = document.createElement('span'); ch.innerHTML = html(cfmt(c, p));
    const diff = !nn(c) && !nn(p) ? c - p : 0;
    if (good && diff) ch.className = diff * good > 0 ? 'good' : 'bad';
    const pv = document.createElement('span'); pv.dataset.source = 'by_dev_period'; pv.dataset.field = 'prev_' + f; pv.dataset.where = w; pv.innerHTML = html(` · לפני ${pfmt(p)}`);
    d.append(ch, pv); box.append(lb, v, d); kp.append(box);
  }

  // ---------- shared helpers ----------
  const tip = (el) => { const card = el.closest('.card'); let t = card.querySelector(':scope > .tip'); if (!t) { t = document.createElement('div'); t.className = 'tip'; t.hidden = true; card.append(t); } return t; };
  const showTip = (el, ev, html) => { const card = el.closest('.card'), t = tip(el); t.innerHTML = html; t.hidden = false; const cr = card.getBoundingClientRect(); let x = ev.clientX - cr.left + 14; const y = ev.clientY - cr.top + 14; if (x + t.offsetWidth > cr.width - 6) x = ev.clientX - cr.left - t.offsetWidth - 14; t.style.left = Math.max(4, x) + 'px'; t.style.top = y + 'px'; };
  const hideTip = (el) => { const t = el.closest('.card').querySelector(':scope > .tip'); if (t) t.hidden = true; };
  const textW = (svg, texts, cls = 'lab') => { const g = svg.append('g'); let m = 0; texts.forEach((t) => { m = Math.max(m, g.append('text').attr('class', cls).text(t).node().getComputedTextLength()); }); g.remove(); return m; };
  const legend = (id, items) => $(id).replaceChildren(...items.map(([l, c]) => { const s = document.createElement('span'); const i = document.createElement('i'); i.style.background = c; s.append(i, l); return s; }));

  // Horizontal bars, RTL: names on the right, bars grow leftwards from zero; label "value \u200F·\u200F insight".
  function hbars(id, items, series, o = {}) {
    const el = $(id); el.innerHTML = '';
    items = [...items].sort((a, b) => (nn(b[series[0].key]) ? -Infinity : b[series[0].key]) - (nn(a[series[0].key]) ? -Infinity : a[series[0].key]));
    const W = Math.max(280, el.clientWidth), bandH = series.length > 1 ? 9 * series.length + 14 : 24, H = items.length * bandH + 26;
    const svg = d3.select(el).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`);
    const nameW = Math.min(W * 0.34, textW(svg, items.map((d) => d.dev)) + 10);
    const labW = Math.min(W * (o.cap ? 0.42 : 0.3), textW(svg, items.map((d) => o.label(d)), '') + 10);
    const vals = items.flatMap((d) => series.map((s) => d[s.key])).filter((v) => !nn(v)).map((v) => (o.cap ? Math.min(o.cap, v) : v));
    const lo = Math.min(0, d3.min(vals) ?? 0, o.ref ?? 0), hi = Math.max(0, d3.max(vals) ?? 1, o.ref ?? 0);
    const x = d3.scaleLinear([lo, hi], [W - nameW, labW]).nice().clamp(true);
    const y = d3.scaleBand(items.map((d) => d.dev), [4, H - 22]).padding(0.22);
    const sb = d3.scaleBand(series.map((s) => s.key), [0, y.bandwidth()]).padding(0.12);
    const nt = W < 520 ? (o.cap ? 2 : 3) : 4;
    svg.append('g').selectAll('line').data(x.ticks(nt)).join('line').attr('x1', (v) => x(v)).attr('x2', (v) => x(v)).attr('y1', 0).attr('y2', H - 22).style('stroke', 'var(--cds-chart-grid)');
    svg.append('g').selectAll('text').data(x.ticks(nt)).join('text').attr('x', (v) => x(v)).attr('y', H - 6).attr('text-anchor', 'middle').text((v) => o.tick(v));
    svg.append('line').attr('x1', x(0)).attr('x2', x(0)).attr('y1', 0).attr('y2', H - 22).style('stroke', 'var(--cds-chart-axis)');
    if (!nn(o.ref)) svg.append('line').attr('x1', x(o.ref)).attr('x2', x(o.ref)).attr('y1', 0).attr('y2', H - 22).style('stroke', o.refColor || 'var(--cds-chart-reference)').attr('stroke-dasharray', '4 3');
    const g = svg.append('g').selectAll('g').data(items).join('g').attr('opacity', (d) => op(d.dev)).style('cursor', 'pointer').on('click', (ev, d) => setFocus(d.dev));
    g.append('text').attr('class', 'lab').attr('x', W - 2).attr('y', (d) => y(d.dev) + y.bandwidth() / 2).attr('dy', '.35em').attr('text-anchor', 'end').text((d) => d.dev);
    series.forEach((s) => g.filter((d) => !nn(d[s.key])).append('rect')
      .attr('x', (d) => Math.min(x(0), x(d[s.key]))).attr('width', (d) => Math.max(1.5, Math.abs(x(d[s.key]) - x(0))))
      .attr('y', (d) => y(d.dev) + sb(s.key)).attr('height', sb.bandwidth()).attr('rx', 3)
      .style('fill', (d) => (typeof s.color === 'function' ? s.color(d) : s.color)));
    g.append('rect').attr('x', 0).attr('width', W).attr('y', (d) => y(d.dev)).attr('height', y.bandwidth()).style('fill', 'transparent')
      .on('mousemove', (ev, d) => showTip(el, ev, `<div class="t">${esc(d.dev)}</div>${series.map((s) => `${series.length > 1 ? `<i style="background:${typeof s.color === 'function' ? s.color(d) : s.color}"></i>` : ''}${esc(s.label)}: ${esc(ltr(o.fmt(d[s.key])))}`).join('<br>')}`))
      .on('mouseleave', () => hideTip(el));
    const k = series[0].key;
    g.append('text').attr('x', (d) => (nn(d[k]) ? x(0) : Math.min(x(0), x(d[k]))) - 5).attr('y', (d) => y(d.dev) + (series.length > 1 ? sb(k) + sb.bandwidth() / 2 : y.bandwidth() / 2)).attr('dy', '.35em')
      .style('direction', 'rtl').style('unicode-bidi', 'embed').attr('text-anchor', 'start').style('fill', 'var(--color-fg)').text((d) => (nn(d[k]) ? 'אין נתון' : o.label(d)));
  }
  const item = (d, f) => ({ dev: d, P1: row(d, 'P1')[f] ?? null, P2: row(d, 'P2')[f] ?? null, P3: row(d, 'P3')[f] ?? null, ALL: row(d, 'ALL')[f] ?? null, r: row(d, 'ALL'), n: row(d, 'P3') });
  const three = [{ key: 'P3', label: PL.P3, color: C.now }, { key: 'P2', label: PL.P2, color: C.mid }, { key: 'P1', label: PL.P1, color: C.old }];
  const two = three.slice(0, 2);
  const devColor = (d) => color(d.dev);

  // ---------- pricing map ----------
  (() => {
    const el = $('map-chart'); el.innerHTML = '';
    const W = Math.max(300, el.clientWidth), H = W < 560 ? 460 : 420, m = { t: 26, r: 24 + Math.min(34, W / 28), b: 44, l: 52 };
    const has = (r) => r && !nn(r.med_vs_app) && !nn(r.med_gap);
    const pts0 = devs.map((d) => ({ d, now: row(d, 'P3'), prev: row(d, 'P2') }));
    const shown = pts0.filter((p) => has(p.now));
    const all = pts0.flatMap((p) => [p.now, p.prev]).filter(has);
    const CAP = 100, x = d3.scaleLinear([Math.min(0, d3.min(all, (r) => r.med_vs_app)), Math.min(CAP, Math.max(0, d3.max(all, (r) => r.med_vs_app)))], [m.l, W - m.r]).nice().clamp(true);
    const y = d3.scaleLinear([0, d3.max(all, (r) => r.med_gap) || 1], [H - m.b, m.t]).nice();
    const rad = d3.scaleSqrt([0, d3.max(shown, (p) => p.now.total_m) || 1], [6, Math.min(34, W / 28)]);
    const svg = d3.select(el).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`);
    svg.append('defs').append('marker').attr('id', 'mk-arr').attr('viewBox', '0 0 10 10').attr('refX', 9).attr('refY', 5).attr('markerWidth', 7).attr('markerHeight', 7).attr('orient', 'auto').append('path').attr('d', 'M0,1L10,5L0,9z').style('fill', 'var(--color-fg-muted)');
    svg.append('g').selectAll('line').data(y.ticks(5)).join('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', (v) => y(v)).attr('y2', (v) => y(v)).style('stroke', 'var(--cds-chart-grid)');
    svg.append('g').selectAll('text').data(y.ticks(5)).join('text').attr('x', m.l - 6).attr('y', (v) => y(v)).attr('dy', '.35em').attr('text-anchor', 'end').text((v) => f0(v) + '%');
    svg.append('g').selectAll('text').data(x.ticks(W < 560 ? 3 : 6)).join('text').attr('x', (v) => x(v)).attr('y', H - m.b + 16).attr('text-anchor', 'middle').text((v) => ltr(sg(v)));
    svg.append('text').attr('x', (m.l + W - m.r) / 2).attr('y', H - 6).attr('text-anchor', 'middle').text('זכייה מול השומה (חציון)');
    svg.append('text').attr('x', 4).attr('y', m.t - 12).attr('text-anchor', 'start').text('פער מההצעה השנייה');
    // quadrants, split by the appraisal (x=0) and the peer median gap
    const my = d3.median(shown, (p) => p.now.med_gap), mx = d3.median(shown, (p) => p.now.med_vs_app);
    const qy = nn(my) ? (H - m.b + m.t) / 2 : y(my);
    const quad = (xx, yy, anchor, t) => svg.append('text').attr('class', 'quad').attr('x', xx).attr('y', yy).attr('text-anchor', anchor).text(t);
    if (W >= 560) {
      quad(m.l + 6, H - m.b - 6, 'start', 'משמעת: זול מהשומה, פער קטן');
      quad(m.l + 6, m.t + 12, 'start', 'זול, אבל משאיר כסף');
      quad(W - m.r - 6, m.t + 12, 'end', 'לחץ: מעל השומה, פער גדול');
      quad(W - m.r - 6, H - m.b - 6, 'end', 'יקר אבל מדויק');
    }
    if (!nn(my)) { svg.append('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', qy).attr('y2', qy).style('stroke', 'var(--cds-chart-reference)').attr('stroke-dasharray', '5 4'); svg.append('text').attr('x', m.l + 6).attr('y', qy - 5).attr('text-anchor', 'start').text(`חציון ${f1(my)}%`); }
    if (!nn(mx)) svg.append('line').attr('x1', x(mx)).attr('x2', x(mx)).attr('y1', m.t).attr('y2', H - m.b).style('stroke', 'var(--cds-chart-reference)').attr('stroke-dasharray', '5 4');
    svg.append('line').attr('x1', x(0)).attr('x2', x(0)).attr('y1', m.t).attr('y2', H - m.b).style('stroke', C.crit).attr('stroke-width', 1.5);
    svg.append('text').attr('x', x(0) + 4).attr('y', H - m.b - 24).attr('text-anchor', 'start').style('fill', C.crit).text('השומה');
    const order = [...shown].sort((a, b) => (S.focus === a.d) - (S.focus === b.d) || b.now.total_m - a.now.total_m);
    const g = svg.append('g').selectAll('g').data(order).join('g').attr('opacity', (p) => op(p.d)).style('cursor', 'pointer').on('click', (ev, p) => setFocus(p.d));
    g.filter((p) => has(p.prev)).append('line').each(function (p) {
      const x1 = x(p.prev.med_vs_app), y1 = y(p.prev.med_gap), x2 = x(p.now.med_vs_app), y2 = y(p.now.med_gap);
      const len = Math.hypot(x2 - x1, y2 - y1), cut = rad(p.now.total_m) + 2;
      if (len <= cut + 4) return;
      d3.select(this).attr('x1', x1).attr('y1', y1).attr('x2', x2 - (x2 - x1) / len * cut).attr('y2', y2 - (y2 - y1) / len * cut).style('stroke', 'var(--color-fg-muted)').style('stroke-opacity', 0.6).attr('stroke-width', 1.2).attr('marker-end', 'url(#mk-arr)');
    });
    g.filter((p) => has(p.prev)).append('circle').attr('cx', (p) => x(p.prev.med_vs_app)).attr('cy', (p) => y(p.prev.med_gap)).attr('r', 3).style('fill', 'none').style('stroke', (p) => color(p.d));
    g.append('circle').attr('cx', (p) => x(p.now.med_vs_app)).attr('cy', (p) => y(p.now.med_gap)).attr('r', (p) => rad(p.now.total_m)).style('fill', (p) => color(p.d)).attr('fill-opacity', 0.5).style('stroke', (p) => color(p.d)).attr('stroke-width', 1.5)
      .on('mousemove', (ev, p) => showTip(el, ev, `<div class="t">${esc(p.d)} \u200F·\u200F 12 החודשים האחרונים</div>מול השומה ${esc(ltr(sg(p.now.med_vs_app)))}<br>פער מהשנייה ${esc(pct(p.now.med_gap))}<br>${esc(mil(p.now.total_m))} מ׳ ₪ \u200F·\u200F ${p.now.lots} מגרשים${has(p.prev) ? `<div class="t">לפני: ${esc(ltr(sg(p.prev.med_vs_app)))} \u200F·\u200F ${esc(pct(p.prev.med_gap))}</div>` : ''}`))
      .on('mouseleave', () => hideTip(el));
    // labels: beside the bubble, flipped at the edge, nudged down on collision
    const placed = [];
    g.append('text').attr('class', 'lab').each(function (p) {
      const t = d3.select(this).text(p.now.med_vs_app > CAP ? `${p.d} ${ltr(sg(p.now.med_vs_app))}` : p.d).style('direction', 'rtl').style('unicode-bidi', 'embed'), tw = this.getComputedTextLength(), r = rad(p.now.total_m);
      let lx = x(p.now.med_vs_app) + r + 4, anchor = 'start';
      if (lx + tw > W - m.r) { lx = x(p.now.med_vs_app) - r - 4; anchor = 'end'; }
      let ly = y(p.now.med_gap);
      const box = () => (anchor === 'start' ? [lx, lx + tw] : [lx - tw, lx]);
      while (placed.some((q) => Math.abs(q.y - ly) < 13 && !(box()[1] < q.x0 || box()[0] > q.x1))) ly += 13;
      const [x0, x1] = box(); placed.push({ x0, x1, y: ly });
      t.attr('x', lx).attr('y', ly).attr('dy', '.35em').attr('text-anchor', anchor === 'start' ? 'end' : 'start');
    });
    const miss = pts0.filter((p) => !has(p.now)).map((p) => p.d);
    $('map-missing').textContent = miss.length ? `אין נתון ל־12 החודשים האחרונים (חסרה שומה או הצעה שנייה תקינה): ${miss.join(', ')}.` : '';
  })();

  // ---------- ranking ----------
  if (R.status === 'ok') {
    const tb = $('rank-table').querySelector('tbody'); tb.replaceChildren();
    const n = R.data.length;
    const heat = (rk) => (rk <= 2 ? 'color-mix(in srgb, var(--color-ok) 15%, transparent)' : rk > n - 2 ? 'color-mix(in srgb, var(--color-bad) 15%, transparent)' : 'transparent');
    const fv = { total_m: (v) => mil(v), lots: f0, places: f0, med_vs_app: (v) => ltr(sg(v)), med_gap: pct, med_bids: f1 };
    for (const o of R.data) {
      const tr = document.createElement('tr'); tr.dataset.key = o.developer; tr.tabIndex = 0;
      if (S.focus) tr.className = S.focus === o.developer ? 'hi' : 'dim';
      tr.addEventListener('click', () => setFocus(o.developer));
      tr.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setFocus(o.developer); } });
      const td = (t, cls) => { const c = document.createElement('td'); if (cls) c.className = cls; if (t instanceof Node) c.append(t); else c.innerHTML = html(t); tr.append(c); return c; };
      td(o.final_rank, 'rk');
      const nm = document.createElement('span'); const dot = document.createElement('i'); dot.className = 'dot'; dot.style.background = color(o.developer); nm.append(dot, o.developer); td(nm);
      for (const f of ['total_m', 'lots', 'places', 'med_vs_app', 'med_gap', 'med_bids']) { const c = td(`${o['rank_' + f]} \u200F·\u200F ${fv[f](o['val_' + f])}`, 'n'); c.style.background = heat(o['rank_' + f]); }
      td(f1(o.avg_rank), 'n');
      tb.append(tr);
    }
  }

  // ---------- scale & mix ----------
  legend('leg-win', three.map((s) => [s.label, s.color]));
  hbars('c-win', devs.map((d) => item(d, 'total_m')), three, { fmt: mil, tick: f0, label: (d) => `${mil(d.P3)} \u200F·\u200F ${sg(d.n.chg_pct_total_m)}` });
  (() => {
    const el = $('c-mix'); el.innerHTML = '';
    const parts = [['free_m', 'שוק חופשי', dash.colors[0]], ['prog_m', 'מחיר מטרה / למשתכן', dash.colors[2]], ['rent_m', 'דיור להשכרה', dash.colors[4]]];
    legend('leg-mix', parts.map(([, l, c]) => [l, c]));
    const items = devs.map((d) => row(d, 'ALL')).sort((a, b) => b.total_m - a.total_m);
    const W = Math.max(280, el.clientWidth), H = items.length * 26 + 26;
    const svg = d3.select(el).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`);
    const lab = (r) => `${mil(r.total_m)} \u200F·\u200F ${pct(r.prog_share_pct)}`;
    const nameW = Math.min(W * 0.34, textW(svg, devs) + 10), labW = Math.min(W * 0.3, textW(svg, items.map(lab), '') + 10);
    const x = d3.scaleLinear([0, d3.max(items, (r) => r.total_m) || 1], [W - nameW, labW]).nice();
    const y = d3.scaleBand(items.map((r) => r.developer), [4, H - 22]).padding(0.28);
    svg.append('g').selectAll('text').data(x.ticks(W < 520 ? 3 : 4)).join('text').attr('x', (v) => x(v)).attr('y', H - 6).attr('text-anchor', 'middle').text(f0);
    const g = svg.append('g').selectAll('g').data(items).join('g').attr('opacity', (r) => op(r.developer)).style('cursor', 'pointer').on('click', (ev, r) => setFocus(r.developer));
    g.append('text').attr('class', 'lab').attr('x', W - 2).attr('y', (r) => y(r.developer) + y.bandwidth() / 2).attr('dy', '.35em').attr('text-anchor', 'end').text((r) => r.developer);
    g.each(function (r) {
      let acc = 0; const gg = d3.select(this);
      for (const [f, l, c] of parts) {
        const v = r[f] || 0; if (!v) continue;
        gg.append('rect').attr('x', x(acc + v)).attr('width', Math.max(1, x(acc) - x(acc + v))).attr('y', y(r.developer)).attr('height', y.bandwidth()).style('fill', c)
          .on('mousemove', (ev) => showTip(el, ev, `<div class="t">${esc(r.developer)}</div><i style="background:${c}"></i>${esc(l)}: ${esc(mil(v))} מ׳ ₪ (${esc(pct(v / r.total_m * 100))})`)).on('mouseleave', () => hideTip(el));
        acc += v;
      }
      gg.append('text').attr('x', x(acc) - 5).attr('y', y(r.developer) + y.bandwidth() / 2).attr('dy', '.35em').style('direction', 'rtl').style('unicode-bidi', 'embed').attr('text-anchor', 'start').style('fill', 'var(--color-fg)').text(lab(r));
    });
  })();
  hbars('c-devshare', devs.map((d) => item(d, 'dev_share_pct')), [{ key: 'ALL', label: 'חלק הפיתוח', color: devColor }], { fmt: pct, tick: (v) => f0(v) + '%', ref: row(G, 'ALL').dev_share_pct, label: (d) => `${pct(d.ALL)} \u200F·\u200F ${mil(d.r.dev_m)} מ׳ ₪` });

  // ---------- price ----------
  legend('leg-vs', three.map((s) => [s.label, s.color]));
  hbars('c-vsapp', devs.map((d) => item(d, 'med_vs_app')), three, { fmt: sg, tick: sg, cap: 100, ref: 0, refColor: C.crit, label: (d) => `${sg(d.P3)} \u200F·\u200F ${pts(d.n.chg_med_vs_app)}` });
  hbars('c-unit', devs.map((d) => item(d, 'k_per_unit')), [{ key: 'ALL', label: 'אלפי ₪ ליח״ד', color: devColor }], { fmt: f0, tick: f0, ref: row(G, 'ALL').k_per_unit, label: (d) => `${f0(d.ALL)} \u200F·\u200F ${f0(d.r.units)} יח״ד` });

  // ---------- competition ----------
  legend('leg-gap', two.map((s) => [s.label, s.color]));
  hbars('c-gap', devs.map((d) => item(d, 'med_gap')), two, { fmt: pct, tick: (v) => f0(v) + '%', ref: row(G, 'P3').med_gap, label: (d) => `${pct(d.P3)} \u200F·\u200F ${mil(d.n.left_m)} מ׳ ₪` });
  hbars('c-single', devs.map((d) => item(d, 'single_bid')), [{ key: 'ALL', label: 'הצעה יחידה', color: devColor }], { fmt: f0, tick: f0, label: (d) => `${f0(d.ALL)} \u200F·\u200F ${pct(d.r.single_share_pct)}` });
  hbars('c-bids', devs.map((d) => item(d, 'med_bids')), [{ key: 'ALL', label: 'חציון מתחרים', color: devColor }], { fmt: f1, tick: f0, ref: row(G, 'ALL').med_bids, label: (d) => `${f1(d.ALL)} \u200F·\u200F ${f0(d.r.lots)} מגרשים` });

  // ---------- insights ----------
  const il = $('ins-list'); il.replaceChildren();
  if (I.status === 'ok') for (const x of I.data) {
    const li = document.createElement('li'); li.style.opacity = op(x.developer, 0.45);
    const p = document.createElement('span'); p.className = 'pill ' + x.tone; p.textContent = x.pill;
    const t = document.createElement('span'); t.className = 'x';
    const main = document.createElement('span'); main.dataset.source = 'insights'; main.dataset.field = 'text'; main.dataset.where = 'id=' + x.id; main.textContent = x.text;
    const so = document.createElement('span'); so.className = 'so'; so.dataset.source = 'insights'; so.dataset.field = 'so'; so.dataset.where = 'id=' + x.id; so.textContent = x.so;
    t.append(main, so); li.append(p, t); il.append(li);
  }

  // ---------- tender terms cards ----------
  const tc = $('tcards'); tc.replaceChildren();
  if (TB.status === 'ok') for (const d of devs) {
    const r = TB.data.find((x) => x.developer === d); if (!r) continue;
    const card = document.createElement('article'); card.className = 'tcard' + (S.focus && S.focus !== d ? ' dim' : ''); card.tabIndex = 0;
    card.addEventListener('click', (e) => { if (!e.target.closest('a')) setFocus(d); });
    const h = document.createElement('h3'); const i = document.createElement('i'); i.style.background = color(d); h.append(i, d);
    const dl = document.createElement('dl');
    const kv = (k, field, v) => { const dt = document.createElement('dt'); dt.textContent = k; const dd = document.createElement('dd'); dd.dataset.source = 'terms_by_dev'; dd.dataset.field = field; dd.dataset.where = 'developer=' + enc(d); dd.textContent = v; dl.append(dt, dd); };
    kv('מכרזים \u200F·\u200F מגרשים', 'tenders', `${f0(r.tenders)} \u200F·\u200F ${f0(r.lots)}`);
    kv('סוגי מכרז', 'types', r.types);
    kv('מחיר סף מול שומה', 'med_reserve_pct', nn(r.med_reserve_pct) ? 'אין נתון' : r.med_reserve_pct < 0.01 ? 'סמלי (1 ₪ במקור)' : `חציון ${pct(r.med_reserve_pct)}`);
    kv('מגבלת מגרש אחד למציע', 'capped_lots', `${f0(r.capped_lots)} מתוך ${f0(r.lots)} מגרשים`);
    kv('הוצאות פיתוח', 'dev_m', `${mil(r.dev_m)} מ׳ ₪`);
    const ul = document.createElement('ul');
    for (const t of r.top) { const li = document.createElement('li'); const a = document.createElement('a'); a.href = t.url; a.target = '_blank'; a.rel = 'noopener'; a.textContent = `${t.tender} \u200F·\u200F ${t.place}`; const v = document.createElement('span'); v.textContent = `${mil(t.total)} מ׳ ₪ \u200F·\u200F ${t.lots} מג׳`; li.append(a, v); ul.append(li); }
    card.append(h, dl, ul); tc.append(card);
  }

  // ---------- all-data explorer ----------
  const M = [
    ['היקף', [['total_m', 'זכיות כולל פיתוח (מ׳ ₪)', mil], ['win_m', 'סכום הזכייה (מ׳ ₪)', mil], ['dev_m', 'הוצאות פיתוח (מ׳ ₪)', mil], ['lots', 'מגרשים שנזכו', f0], ['joint_m', 'זכיות במשותף, סכום מלא (מ׳ ₪)', mil], ['tenders', 'מכרזים', f0]]],
    ['תמהיל', [['free_m', 'שוק חופשי (מ׳ ₪)', mil], ['prog_m', 'מחיר מטרה / למשתכן (מ׳ ₪)', mil], ['rent_m', 'דיור להשכרה (מ׳ ₪)', mil], ['prog_share_pct', 'חלק מחיר מטרה', pct], ['dev_share_pct', 'חלק הוצאות הפיתוח', pct]]],
    ['מחיר', [['med_vs_app', 'חציון זכייה מול שומה', sg], ['k_per_unit', 'אלפי ₪ ליחידת דיור', f0], ['units', 'יחידות דיור מיוחסות', f0]]],
    ['תחרות', [['med_gap', 'חציון פער מההצעה השנייה', pct], ['left_m', 'כסף על השולחן (מ׳ ₪)', mil], ['med_bids', 'חציון הצעות תקינות למגרש', f1], ['single_bid', 'זכיות בהצעה יחידה', f0]]],
    ['פריסה וריכוז', [['places', 'יישובים', f0], ['regions', 'מרחבים', f0], ['top_tender_share_pct', 'חלק המכרז הגדול', pct]]],
  ];
  const flat = M.flatMap(([, ms]) => ms);
  const sel = $('metric');
  if (!sel.options.length) { for (const [grp, ms] of M) { const og = document.createElement('optgroup'); og.label = grp; ms.forEach(([k, l]) => og.append(new Option(l, k))); sel.append(og); } sel.addEventListener('change', () => window.DV.redraw()); }
  const [mk, ml, mf] = flat.find((x) => x[0] === sel.value) || flat[0];
  const isPts = ['med_vs_app', 'med_gap', 'dev_share_pct', 'prog_share_pct', 'top_tender_share_pct'].includes(mk);
  (() => {
    const el = $('c-all'); el.innerHTML = '';
    const ps = ['P1', 'P2', 'P3'];
    const series = devs.map((d) => ({ d, v: ps.map((p) => ({ p, v: row(d, p)[mk] ?? null })) }));
    const vs = series.flatMap((s) => s.v.map((x) => x.v)).filter((v) => !nn(v));
    const W = Math.max(300, el.clientWidth), H = 280;
    const svg = d3.select(el).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`);
    const y = d3.scaleLinear([Math.min(0, d3.min(vs) ?? 0), Math.max(0, d3.max(vs) ?? 1)], [H - 30, 14]).nice();
    const tickW = textW(svg, y.ticks(4).map((v) => mf(v)), '') + 10;
    const ends = series.map((s) => ({ d: s.d, v: s.v[2].v })).filter((e) => !nn(e.v));
    const endW = Math.min(W * 0.36, textW(svg, ends.map((e) => `${e.d}  ${mf(e.v)}`)) + 16);
    // the time axis runs left to right, as in any Hebrew financial chart; names sit after the latest point
    const x = d3.scalePoint(ps, [tickW + 10, W - endW]).padding(0.08);
    svg.append('g').selectAll('line').data(y.ticks(4)).join('line').attr('x1', tickW).attr('x2', W - endW + 6).attr('y1', (v) => y(v)).attr('y2', (v) => y(v)).style('stroke', 'var(--cds-chart-grid)');
    svg.append('g').selectAll('text').data(y.ticks(4)).join('text').attr('x', tickW - 6).attr('y', (v) => y(v)).attr('dy', '.35em').attr('text-anchor', 'end').text((v) => mf(v));
    svg.append('g').selectAll('text').data(ps).join('text').attr('x', (p) => x(p)).attr('y', H - 8).attr('text-anchor', 'middle').text((p) => PL[p]);
    if (mk === 'med_vs_app') { svg.append('line').attr('x1', tickW).attr('x2', W - endW + 6).attr('y1', y(0)).attr('y2', y(0)).style('stroke', C.crit).attr('stroke-dasharray', '4 3'); svg.append('text').attr('x', tickW + 4).attr('y', y(0) - 5).attr('text-anchor', 'start').style('fill', C.crit).text('השומה'); }
    const line = d3.line().defined((d) => !nn(d.v)).x((d) => x(d.p)).y((d) => y(d.v));
    const ordered = [...series].sort((a, b) => (S.focus === a.d) - (S.focus === b.d));
    const g = svg.append('g').selectAll('g').data(ordered).join('g').attr('opacity', (s) => op(s.d));
    g.append('path').attr('d', (s) => line(s.v)).style('fill', 'none').style('stroke', (s) => (S.focus && S.focus !== s.d ? 'var(--cds-chart-muted)' : color(s.d))).attr('stroke-width', (s) => (S.focus === s.d ? 3 : 2)).attr('stroke-linecap', 'round').attr('stroke-linejoin', 'round');
    g.selectAll('circle').data((s) => s.v.filter((d) => !nn(d.v)).map((d) => ({ ...d, d: s.d }))).join('circle').attr('cx', (d) => x(d.p)).attr('cy', (d) => y(d.v)).attr('r', 3.2).style('fill', (d) => color(d.d));
    ends.sort((a, b) => y(a.v) - y(b.v));
    let prevY = -Infinity; ends.forEach((e) => { e.y = Math.max(y(e.v), prevY + 13); prevY = e.y; });
    const over = prevY - (H - 34); if (over > 0) ends.forEach((e) => { e.y -= over; });
    svg.append('g').selectAll('text').data(ends).join('text').attr('class', 'lab').attr('x', x('P3') + 10).attr('y', (e) => e.y).attr('dy', '.35em').style('direction', 'rtl').style('unicode-bidi', 'embed').attr('text-anchor', 'end').attr('opacity', (e) => op(e.d)).style('fill', (e) => color(e.d)).text((e) => `${e.d}  ${ltr(mf(e.v))}`);
    const rule = svg.append('line').attr('y1', 14).attr('y2', H - 30).style('stroke', 'var(--cds-chart-axis)').attr('visibility', 'hidden');
    svg.append('rect').attr('x', tickW).attr('width', W - tickW - endW).attr('y', 0).attr('height', H - 30).style('fill', 'transparent')
      .on('mousemove', function (ev) {
        const [mx2, my2] = d3.pointer(ev, this); const p = ps.reduce((a, b) => (Math.abs(x(b) - mx2) < Math.abs(x(a) - mx2) ? b : a));
        rule.attr('x1', x(p)).attr('x2', x(p)).attr('visibility', 'visible');
        const list = series.map((s) => ({ d: s.d, v: s.v.find((q) => q.p === p).v })).filter((q) => !nn(q.v)).sort((a, b) => b.v - a.v);
        showTip(el, ev, `<div class="t">${esc(PL[p])} \u200F·\u200F ${esc(ml)}</div>${list.map((q) => `<i style="background:${color(q.d)}"></i>${esc(q.d)}: ${esc(ltr(mf(q.v)))}`).join('<br>')}`);
        S._near = series.map((s) => ({ d: s.d, v: s.v.find((q) => q.p === p).v })).filter((q) => !nn(q.v)).sort((a, b) => Math.abs(y(a.v) - my2) - Math.abs(y(b.v) - my2))[0]?.d;
      })
      .on('mouseleave', () => { rule.attr('visibility', 'hidden'); hideTip(el); })
      .on('click', () => { if (S._near) setFocus(S._near); });
  })();
  if (Wd.status === 'ok') {
    const tb = $('all-table').querySelector('tbody'); tb.replaceChildren();
    const list = Wd.data.filter((r) => r.metric === mk).sort((a, b) => (a.developer === G) - (b.developer === G) || devs.indexOf(a.developer) - devs.indexOf(b.developer));
    for (const r of list) {
      const tr = document.createElement('tr'); tr.dataset.key = r.key; tr.tabIndex = 0;
      if (S.focus) tr.className = S.focus === r.developer ? 'hi' : r.developer === G ? '' : 'dim';
      if (r.developer !== G) tr.addEventListener('click', () => setFocus(r.developer));
      const td = (t, cls) => { const c = document.createElement('td'); if (cls) c.className = cls; c.innerHTML = html(t); tr.append(c); return c; };
      td(r.developer);
      for (const p of ['P1', 'P2', 'P3']) td(nn(r[p]) ? 'אין נתון' : ltr(mf(r[p])), 'n');
      const c = td(nn(r.chg) ? 'אין נתון' : isPts ? pts(r.chg) : ltr((r.chg > 0 ? '+' : r.chg < 0 ? '−' : '') + mf(Math.abs(r.chg))), 'n');
      if (!nn(r.chg) && r.chg && ['med_vs_app', 'med_gap', 'left_m'].includes(mk)) c.className = 'n ' + (r.chg < 0 ? 'good' : 'bad');
      tb.append(tr);
    }
  }
  const named = location.hash && document.getElementById(location.hash.slice(1));
  if (named && !S._jumped) { S._jumped = true; named.scrollIntoView(); }
};
dash.onData(() => window.DV.redraw());

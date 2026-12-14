/*
 * Karta „Program topení“ pro Home Assistant.
 * Čistý web component bez build kroku. Integrace ho sama registruje (add_extra_js_url),
 * do dashboardu se přidá jako `type: custom:program-topeni-card`.
 *
 * Volitelná konfigurace:
 *   sensor: sensor.program_topeni
 *   switch: switch.program_topeni
 */

const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const DAY_SHORT = { mon: "Po", tue: "Út", wed: "St", thu: "Čt", fri: "Pá", sat: "So", sun: "Ne" };
const DAY_NAME = { mon: "Pondělí", tue: "Úterý", wed: "Středa", thu: "Čtvrtek", fri: "Pátek", sat: "Sobota", sun: "Neděle" };
const DAY_ACC = { mon: "pondělí", tue: "úterý", wed: "středu", thu: "čtvrtek", fri: "pátek", sat: "sobotu", sun: "neděli" };
const TPL_NAME = { workday: "Pracovní den", freeday: "Volný den" };
const WEEKDAY_ABBR = ["ne", "po", "út", "st", "čt", "pá", "so"];
const DAY_TYPE = {
  workday: "Pracovní den",
  freeday: "Volný den",
  holiday: "Svátek",
  vacation_home: "Dovolená doma",
  vacation_away: "Dovolená pryč",
};
const MAX_TRANSITIONS = 8;
const STEP = 0.5;

// ---------------------------------------------------------------- pomocné funkce

const esc = (v) =>
  String(v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const clone = (v) => JSON.parse(JSON.stringify(v));
const fmtTemp = (t) => `${Number(t).toFixed(1).replace(".", ",")} °C`;
const toMin = (s) => +s.slice(0, 2) * 60 + +s.slice(3, 5);
const toTime = (m) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
const pad = (n) => String(n).padStart(2, "0");
const dayKey = (d) => DAYS[(d.getDay() + 6) % 7];
const validTime = (s) => typeof s === "string" && /^([01]\d|2[0-3]):[0-5]\d$/.test(s);
// Seřazená kopie programu; neplatné (rozepsané) časy na konec.
const sortProgram = (p) =>
  [...p].sort((a, b) => (validTime(a.time) ? toMin(a.time) : 1e9) - (validTime(b.time) ? toMin(b.time) : 1e9));

function tempColor(t) {
  if (t <= 16) return "#a9c8ec";
  if (t <= 18) return "#cfe0f2";
  if (t <= 19) return "#fde7a8";
  if (t <= 20) return "#fcd27a";
  if (t <= 21) return "#f9b26b";
  return "#f59a55";
}

function fmtDateTime(d, withTimeOnlyToday = false) {
  const time = `${d.getHours()}:${pad(d.getMinutes())}`;
  const now = new Date();
  if (withTimeOnlyToday && d.toDateString() === now.toDateString()) return time;
  return `${WEEKDAY_ABBR[d.getDay()]} ${d.getDate()}. ${d.getMonth() + 1}. ${time}`;
}

function toLocalInput(d) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

// Svátky ČR – stejný výpočet jako scheduler.py (kvůli kalendáři v kartě).
function easterSunday(y) {
  const a = y % 19, b = Math.floor(y / 100), c = y % 100, d = Math.floor(b / 4), e = b % 4;
  const f = Math.floor((b + 8) / 25), g = Math.floor((b - f + 1) / 3);
  const h = (19 * a + b - d - g + 15) % 30, i = Math.floor(c / 4), k = c % 4;
  const l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451);
  const month = Math.floor((h + l - 7 * m + 114) / 31), day = ((h + l - 7 * m + 114) % 31) + 1;
  return new Date(y, month - 1, day);
}
const FIXED_HOLIDAYS = ["1-1", "5-1", "5-8", "7-5", "7-6", "9-28", "10-28", "11-17", "12-24", "12-25", "12-26"];
function isHoliday(d) {
  if (FIXED_HOLIDAYS.includes(`${d.getMonth() + 1}-${d.getDate()}`)) return true;
  const easter = easterSunday(d.getFullYear());
  const diff = Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - easter) / 86400000);
  return diff === 1 || (diff === -2 && d.getFullYear() >= 2016);
}
function templateDayType(d) {
  if (isHoliday(d)) return "holiday";
  return d.getDay() === 0 || d.getDay() === 6 ? "freeday" : "workday";
}

// ---------------------------------------------------------------- ikony

const ICON = {
  minus: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M5 12h14"/></svg>',
  plus: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
  trash: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg>',
};

// ---------------------------------------------------------------- styly

const STYLE = `
:host{display:block}
.wrap{padding:16px 16px 20px;display:flex;flex-direction:column;gap:16px;color:var(--primary-text-color)}
.muted{color:var(--secondary-text-color);font-size:13px}
.head{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
h1{margin:0;font-size:22px;font-weight:500}
h2{margin:0;font-size:16px;font-weight:500}
.sw{display:flex;align-items:center;gap:10px;font-size:14px;color:var(--secondary-text-color);cursor:pointer}
.toggle{width:52px;height:32px;border-radius:16px;border:none;position:relative;cursor:pointer;background:var(--disabled-color,#bdbdbd);flex:none}
.toggle.on{background:var(--primary-color)}
.toggle span{position:absolute;top:4px;left:4px;width:24px;height:24px;border-radius:12px;background:#fff;transition:left .15s}
.toggle.on span{left:24px}
.off{font-size:13px;color:var(--warning-color,#b26a00);margin-top:-8px}
.status{display:flex;flex-wrap:wrap;align-items:flex-end;gap:12px 24px;padding:16px;border-radius:10px;background:var(--secondary-background-color,#f6f8fa)}
.status.vac{background:rgba(21,101,192,.1)}
.big{font-size:40px;font-weight:500;line-height:1.1}
.next{font-size:18px;font-weight:500}
.chip{margin-left:auto;margin-bottom:6px;font-size:13px;border-radius:12px;padding:4px 10px;background:rgba(2,119,189,.12);color:var(--primary-text-color)}
.chip.vac{background:#1565c0;color:#fff}
.modes{display:flex;gap:4px;padding:4px;border-radius:22px;background:var(--secondary-background-color,#eceff1)}
.modes button{flex:1;min-height:40px;font:inherit;font-size:14px;font-weight:500;border:none;background:transparent;color:var(--secondary-text-color);border-radius:18px;cursor:pointer}
.modes button.on{background:var(--card-background-color,#fff);color:var(--primary-color);box-shadow:0 1px 2px rgba(0,0,0,.2)}
.hint{font-size:13px;color:var(--secondary-text-color)}
.tl{display:flex;flex-direction:column;gap:6px}
.row{display:flex;align-items:center;gap:10px;padding:0;border:none;background:none;font:inherit;color:inherit;cursor:pointer;text-align:left;width:100%}
.row .lbl{flex:none;font-size:14px}
.row.sel .lbl{font-weight:700}
.track{position:relative;flex:1;border-radius:6px;overflow:hidden;background:var(--divider-color,#e0e0e0)}
.row.sel .track{box-shadow:0 0 0 2px var(--primary-color)}
.seg{position:absolute;top:0;bottom:0;border-right:1px solid #fff;box-sizing:border-box;font-size:12px;padding-left:5px;overflow:hidden;white-space:nowrap;color:#1f2937}
.now{position:absolute;top:0;bottom:0;width:2px;background:var(--error-color,#c62828)}
.axis{display:flex;justify-content:space-between;font-size:11px;color:var(--secondary-text-color)}
.cal{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:4px}
.cal div{border-radius:8px;padding:6px 2px;text-align:center;font-size:12px;line-height:1.35}
.cal .w{background:rgba(66,133,244,.12)}
.cal .f{background:rgba(245,154,85,.18)}
.box{border:1px solid var(--divider-color,#dadce0);border-radius:10px;padding:16px;display:flex;flex-direction:column;gap:10px}
.boxhead{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.tr{display:flex;align-items:center;gap:8px}
.dot{width:14px;height:14px;border-radius:4px;flex:none}
.temp{width:64px;text-align:center;font-size:16px;font-weight:500}
input[type=time],input[type=datetime-local]{font:inherit;font-size:16px;padding:8px 10px;border:1px solid var(--divider-color,#c4c7c5);border-radius:8px;background:var(--card-background-color,#fff);color:var(--primary-text-color);box-sizing:border-box}
input[type=time]{width:110px}
input[type=datetime-local]{width:100%}
.btns{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.btns.sep{padding-top:10px;border-top:1px solid var(--divider-color,#eee)}
.btns.end{justify-content:flex-end}
.btns.between{justify-content:space-between}
.btn{font:inherit;font-size:14px;font-weight:500;min-height:40px;padding:0 14px;border-radius:20px;border:1px solid var(--divider-color,#c4c7c5);background:var(--card-background-color,#fff);color:var(--primary-text-color);cursor:pointer;display:inline-flex;align-items:center;gap:6px}
.btn.primary{background:var(--primary-color);border-color:var(--primary-color);color:var(--text-primary-color,#fff)}
.btn.danger{color:var(--error-color,#b3261e)}
.btn:disabled{opacity:.45;cursor:default}
.ibtn{width:40px;height:40px;border-radius:20px;border:none;background:transparent;color:var(--secondary-text-color);cursor:pointer;display:inline-flex;align-items:center;justify-content:center;flex:none}
.ibtn:disabled{opacity:.3;cursor:default}
.ibtn.del{margin-left:auto}
.vacrow{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 16px;border-radius:10px;background:var(--secondary-background-color,#f6f8fa);flex-wrap:wrap}
.opts{display:flex;gap:10px;flex-wrap:wrap}
.opt{flex:1;min-width:180px;display:flex;gap:12px;align-items:flex-start;padding:13px;border:1px solid var(--divider-color,#dadce0);border-radius:10px;cursor:pointer}
.opt.on{border:2px solid var(--primary-color);padding:12px}
.opt b{display:block;font-size:15px;font-weight:500}
.grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.grid2 label{display:flex;flex-direction:column;gap:6px;font-size:13px;color:var(--secondary-text-color)}
.check{display:flex;align-items:center;gap:8px;font-size:14px;min-height:32px}
.err{color:var(--error-color,#b3261e);font-size:13px}
.dirty{font-size:13px;color:var(--secondary-text-color);margin-right:auto}
@media (max-width:420px){.grid2{grid-template-columns:1fr}.big{font-size:32px}}
`;

// ---------------------------------------------------------------- karta

class ProgramTopeniCard extends HTMLElement {
  setConfig(config) {
    // Bez sensor/switch v konfiguraci si karta najde entity integrace sama (ID závisí na místnosti apod.).
    this._userConfig = { ...(config || {}) };
    this._config = { ...this._userConfig };
    this._draft = null;
    this._dirty = false;
    this._sel = null;
    this._vac = null; // otevřený formulář dovolené
    this._error = "";
    this._busy = false;
  }

  static getStubConfig() {
    return {};
  }

  getCardSize() {
    return 9;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this.shadowRoot) this._init();
    if (!this._config.sensor || !this._config.switch) this._discover(hass);
    const sensor = hass.states[this._config.sensor];
    const sw = hass.states[this._config.switch];
    if (sensor === this._lastSensor && sw === this._lastSwitch) return;
    this._lastSensor = sensor;
    this._lastSwitch = sw;
    if (!this._dirty && this._schedule) this._draft = this._pickPrograms(this._schedule);
    // Když uživatel zrovna píše do políčka, překreslit jen stav, aby nepřišel o rozepsanou hodnotu.
    const active = this.shadowRoot.activeElement;
    if (active && active.tagName === "INPUT" && this.shadowRoot.getElementById("status")) this._renderStatus();
    else this._render();
  }

  // ------------------------------------------------------------ data

  _discover(hass) {
    const ids = Object.keys(hass.states);
    const registry = hass.entities || {};
    const own = (id) => registry[id] && registry[id].platform === "program_topeni";
    if (!this._config.sensor) {
      this._config.sensor =
        ids.find((id) => id.startsWith("sensor.") && own(id)) ||
        ids.find((id) => id.startsWith("sensor.") && hass.states[id].attributes.schedule && hass.states[id].attributes.climate_entity);
    }
    if (!this._config.switch) {
      const sensorDevice = registry[this._config.sensor] && registry[this._config.sensor].device_id;
      this._config.switch =
        ids.find((id) => id.startsWith("switch.") && own(id) && (!sensorDevice || registry[id].device_id === sensorDevice)) ||
        (ids.includes("switch.program_topeni") ? "switch.program_topeni" : undefined);
    }
  }

  get _sensor() {
    return this._hass && this._hass.states[this._config.sensor];
  }

  get _schedule() {
    const s = this._sensor;
    return s && s.attributes.schedule;
  }

  get _range() {
    const climate = this._sensor && this._hass.states[this._sensor.attributes.climate_entity];
    const min = Number(climate && climate.attributes.min_temp);
    const max = Number(climate && climate.attributes.max_temp);
    return [Number.isFinite(min) ? min : 5, Number.isFinite(max) ? max : 30];
  }

  _pickPrograms(s) {
    return clone({ mode: s.mode, week: s.week, templates: s.templates });
  }

  _keys() {
    return this._draft.mode === "week" ? DAYS : ["workday", "freeday"];
  }

  _program(key) {
    return this._draft.mode === "week" ? this._draft.week[key] : this._draft.templates[key];
  }

  _setProgram(key, program) {
    if (this._draft.mode === "week") this._draft.week[key] = program;
    else this._draft.templates[key] = program;
    this._dirty = true;
  }

  // Kontrola celého konceptu – jen při uložení (a pak průběžně, dokud chyby nezmizí).
  _errors() {
    const errors = [];
    const check = (name, program) => {
      if (program.some((t) => !validTime(t.time))) {
        errors.push(`${name}: vyplňte všechny časy celé (HH:MM)`);
        return;
      }
      const p = sortProgram(program);
      if (p[0].time !== "00:00") errors.push(`${name}: první přechod musí být v 00:00`);
      const times = p.map((t) => t.time);
      if (new Set(times).size !== times.length) errors.push(`${name}: dva přechody ve stejný čas`);
    };
    DAYS.forEach((d) => check(DAY_NAME[d], this._draft.week[d]));
    Object.keys(TPL_NAME).forEach((t) => check(TPL_NAME[t], this._draft.templates[t]));
    return errors;
  }

  _activeKey() {
    const type = this._sensor && this._sensor.attributes.day_type;
    if (type === "vacation_away") return null;
    if (this._draft.mode === "week") return type === "vacation_home" ? null : dayKey(new Date());
    if (type === "vacation_home") return "freeday";
    return templateDayType(new Date()) === "workday" ? "workday" : "freeday";
  }

  // ------------------------------------------------------------ vykreslení

  _init() {
    this.attachShadow({ mode: "open" });
    this.shadowRoot.addEventListener("click", (e) => this._onClick(e));
    this.shadowRoot.addEventListener("change", (e) => this._onChange(e));
  }

  _render() {
    const sensor = this._sensor;
    if (!sensor || !this._schedule) {
      this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card><div class="wrap">
        <h1>Program topení</h1>
        <div class="err">${
          this._config.sensor
            ? `Entita ${esc(this._config.sensor)} není k dispozici.`
            : "Nenašel jsem senzor integrace Program topení."
        } Je integrace Program topení nastavená?</div>
      </div></ha-card>`;
      return;
    }
    if (!this._draft) this._draft = this._pickPrograms(this._schedule);
    if (this._sel && !this._keys().includes(this._sel)) this._sel = null;

    this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card><div class="wrap">
      ${this._renderHead()}
      <div id="status">${this._statusHtml()}</div>
      ${this._renderModes()}
      <div id="tl">${this._renderTimeline()}</div>
      ${
        this._draft.mode === "week"
          ? `<div class="btns"><span class="muted">Ze šablon:</span>
              <button class="btn" data-action="fill-week">Po–Pá pracovní den, So–Ne volný den</button></div>`
          : ""
      }
      ${this._draft.mode === "templates" ? this._renderCalendar() : ""}
      ${this._sel ? this._renderEditor() : ""}
      ${this._renderVacation()}
      <div id="save" style="display:flex;flex-direction:column;gap:8px">${this._renderSave()}</div>
    </div></ha-card>`;
  }

  _renderStatus() {
    const el = this.shadowRoot.getElementById("status");
    if (el) el.innerHTML = this._statusHtml();
  }

  _renderHead() {
    const sw = this._hass.states[this._config.switch];
    const on = sw && sw.state === "on";
    return `<div class="head">
        <div>
          <h1>Program topení</h1>
          <div class="muted">${esc(this._sensor.attributes.climate_entity || "")}</div>
        </div>
        <label class="sw">Program řídí termostat
          <button class="toggle ${on ? "on" : ""}" role="switch" aria-checked="${on}" aria-label="Program řídí termostat"
            data-action="toggle" ${sw ? "" : "disabled"}><span></span></button>
        </label>
      </div>
      ${on ? "" : '<div class="off">Program je vypnutý, termostat drží ruční nastavení.</div>'}`;
  }

  _statusHtml() {
    const a = this._sensor.attributes;
    const vac = a.day_type && a.day_type.startsWith("vacation");
    const chip = a.day_type === "week" ? DAY_NAME[dayKey(new Date())] : DAY_TYPE[a.day_type] || "";
    const next = a.next_change
      ? `${fmtDateTime(new Date(a.next_change), true)} → ${fmtTemp(a.next_temperature)}`
      : "beze změny";
    const value = Number(this._sensor.state);
    return `<div class="status ${vac ? "vac" : ""}">
        <div><div class="muted">Teď</div><div class="big">${Number.isFinite(value) ? fmtTemp(value) : "–"}</div></div>
        <div style="padding-bottom:4px"><div class="muted">Příště</div><div class="next">${esc(next)}</div></div>
        ${chip ? `<div class="chip ${vac ? "vac" : ""}">${esc(chip)}</div>` : ""}
      </div>`;
  }

  _renderModes() {
    const m = this._draft.mode;
    const changed = m !== this._schedule.mode;
    return `<div class="modes" role="group" aria-label="Režim programu">
        <button class="${m === "week" ? "on" : ""}" data-action="mode" data-mode="week" aria-pressed="${m === "week"}">Týden Po–Ne</button>
        <button class="${m === "templates" ? "on" : ""}" data-action="mode" data-mode="templates" aria-pressed="${m === "templates"}">Pracovní a volné dny</button>
      </div>
      ${changed ? '<div class="hint">Režim se změní až po uložení programu.</div>' : ""}`;
  }

  _renderTimeline() {
    const week = this._draft.mode === "week";
    const active = this._activeKey();
    const now = new Date();
    const nowPct = ((now.getHours() * 60 + now.getMinutes()) / 1440) * 100;
    const height = week ? 30 : 36;
    const lblWidth = week ? 26 : 96;
    const rows = this._keys()
      .map((key) => {
        // Osa kreslí seřazený program bez rozepsaných časů; editor drží pořadí, v jakém se píše.
        const p = sortProgram(this._program(key)).filter((t) => validTime(t.time));
        const segs = p
          .map((t, i) => {
            const a = toMin(t.time);
            const b = i + 1 < p.length ? toMin(p[i + 1].time) : 1440;
            const w = ((b - a) / 1440) * 100;
            return `<span class="seg" style="left:${(a / 1440) * 100}%;width:${w}%;background:${tempColor(t.temp)};line-height:${height}px">${
              w > 9 ? esc(Number(t.temp).toFixed(1).replace(".", ",")) : ""
            }</span>`;
          })
          .join("");
        const label = week ? DAY_SHORT[key] : TPL_NAME[key];
        return `<button class="row ${this._sel === key ? "sel" : ""}" data-action="select" data-key="${key}"
            aria-expanded="${this._sel === key}" aria-label="Upravit: ${week ? DAY_NAME[key] : TPL_NAME[key]}">
            <span class="lbl" style="width:${lblWidth}px">${label}</span>
            <span class="track" style="height:${height}px">${segs}${
              key === active ? `<span class="now" style="left:${nowPct}%"></span>` : ""
            }</span>
          </button>`;
      })
      .join("");
    return `<div class="tl">${rows}
        <div class="axis" style="margin-left:${lblWidth + 10}px"><span>0</span><span>6</span><span>12</span><span>18</span><span>24</span></div>
      </div>`;
  }

  _renderCalendar() {
    const today = new Date();
    const cells = [];
    for (let i = 0; i < 7; i++) {
      const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() + i);
      const type = templateDayType(d);
      const kind = { workday: "pracovní", freeday: "volný", holiday: "svátek" }[type];
      cells.push(`<div class="${type === "workday" ? "w" : "f"}"><b style="font-weight:500">${DAY_SHORT[dayKey(d)]} ${d.getDate()}.</b><br>${kind}</div>`);
    }
    return `<div class="tl"><div class="hint">Příštích 7 dní · volný den = So, Ne a státní svátek</div><div class="cal">${cells.join("")}</div></div>`;
  }

  _renderEditor() {
    const key = this._sel;
    const week = this._draft.mode === "week";
    const p = this._program(key);
    const [min, max] = this._range;
    const rows = p
      .map(
        (t, i) => `<div class="tr">
          <input type="time" value="${t.time}" data-field="time" data-i="${i}" aria-label="Čas přechodu" ${i === 0 ? "disabled" : ""}>
          <span class="dot" style="background:${tempColor(t.temp)}"></span>
          <button class="ibtn" data-action="dec" data-i="${i}" aria-label="Snížit teplotu" ${t.temp - STEP < min ? "disabled" : ""}>${ICON.minus}</button>
          <span class="temp">${fmtTemp(t.temp)}</span>
          <button class="ibtn" data-action="inc" data-i="${i}" aria-label="Zvýšit teplotu" ${t.temp + STEP > max ? "disabled" : ""}>${ICON.plus}</button>
          ${i > 0 ? `<button class="ibtn del" data-action="del" data-i="${i}" aria-label="Odebrat přechod">${ICON.trash}</button>` : ""}
        </div>`
      )
      .join("");
    const copy = week
      ? `<div class="btns sep"><span class="muted">Vložit šablonu</span>
          <button class="btn" data-action="paste-tpl" data-tpl="workday">Pracovní den</button>
          <button class="btn" data-action="paste-tpl" data-tpl="freeday">Volný den</button></div>
        <div class="btns"><span class="muted">Kopírovat ${DAY_ACC[key]} na</span>
          <button class="btn" data-action="copy" data-target="weekdays">Po–Pá</button>
          <button class="btn" data-action="copy" data-target="weekend">So–Ne</button>
          <button class="btn" data-action="copy" data-target="all">Celý týden</button></div>`
      : `<button class="btn" data-action="copy" data-target="${key === "workday" ? "freeday" : "workday"}">Kopírovat na ${
          key === "workday" ? "volný den" : "pracovní den"
        }</button>`;
    return `<div class="box">
        <div class="boxhead"><h2>${week ? DAY_NAME[key] : `Šablona: ${TPL_NAME[key]}`}</h2>
          <span class="muted">${key === "freeday" ? "Platí i pro dovolenou doma · " : ""}${p.length} z ${MAX_TRANSITIONS} přechodů</span></div>
        ${rows}
        <div class="btns">
          <button class="btn" data-action="add" ${p.length >= MAX_TRANSITIONS ? "disabled" : ""}>${ICON.plus}Přidat přechod</button>
          ${week ? "" : copy}
        </div>
        ${week ? copy : ""}
      </div>`;
  }

  _renderVacation() {
    const v = this._schedule.vacation;
    let text = "Není nastavená";
    if (v) {
      const start = new Date(v.start);
      const range = `${fmtDateTime(start)} – ${v.end ? fmtDateTime(new Date(v.end)) : "bez konce"}`;
      text = `${start > new Date() ? "Naplánovaná: " : ""}${v.type === "away" ? "Pryč" : "Doma"} · ${range}`;
    }
    const row = `<div class="vacrow">
        <div><div style="font-size:14px;font-weight:500">Dovolená</div><div class="muted">${esc(text)}</div></div>
        ${this._vac ? "" : `<button class="btn" data-action="vac-open">${v ? "Upravit" : "Nastavit dovolenou"}</button>`}
      </div>`;
    if (!this._vac) return row;

    const f = this._vac;
    const [min, max] = this._range;
    const homeHint =
      f.type === "home" && this._draft.mode === "week"
        ? '<div class="hint">Dovolená doma jede podle šablony Volný den. Upravíte ji v režimu Pracovní a volné dny (stačí přepnout, upravit a uložit; režim se pak dá přepnout zpět).</div>'
        : "";
    return `${row}<div class="box">
        <h2>Dovolená</h2>
        <div class="opts" role="radiogroup" aria-label="Typ dovolené">
          <label class="opt ${f.type === "away" ? "on" : ""}"><input type="radio" name="vt" value="away" data-field="vac-type" ${f.type === "away" ? "checked" : ""}>
            <span><b>Pryč</b><span class="muted">Celou dobu útlumová teplota</span></span></label>
          <label class="opt ${f.type === "home" ? "on" : ""}"><input type="radio" name="vt" value="home" data-field="vac-type" ${f.type === "home" ? "checked" : ""}>
            <span><b>Doma</b><span class="muted">Každý den jako volný den</span></span></label>
        </div>
        ${homeHint}
        <div class="grid2">
          <label>Od<input type="datetime-local" value="${f.start}" data-field="vac-start"></label>
          <label>Do<input type="datetime-local" value="${f.end}" data-field="vac-end" ${f.noEnd ? "disabled" : ""}></label>
        </div>
        <label class="check"><input type="checkbox" data-field="vac-noend" ${f.noEnd ? "checked" : ""}>Bez konce (do ručního zrušení)</label>
        ${
          f.type === "away"
            ? `<div class="tr"><span style="flex:1;font-size:14px">Útlumová teplota</span>
          <button class="ibtn" data-action="away-dec" aria-label="Snížit útlumovou teplotu" ${f.away - STEP < min ? "disabled" : ""}>${ICON.minus}</button>
          <span class="temp" style="width:76px;font-size:18px">${fmtTemp(f.away)}</span>
          <button class="ibtn" data-action="away-inc" aria-label="Zvýšit útlumovou teplotu" ${f.away + STEP > max ? "disabled" : ""}>${ICON.plus}</button></div>`
            : ""
        }
        ${f.error ? `<div class="err">${esc(f.error)}</div>` : ""}
        <div class="btns sep between">
          ${v ? '<button class="btn danger" data-action="vac-cancel">Zrušit dovolenou</button>' : '<button class="btn" data-action="vac-close">Zavřít</button>'}
          <span class="btns">${v ? '<button class="btn" data-action="vac-close">Zavřít</button>' : ""}
          <button class="btn primary" data-action="vac-save" ${this._busy ? "disabled" : ""}>Uložit dovolenou</button></span>
        </div>
      </div>`;
  }

  _renderSave() {
    const errors = this._showErrors ? this._errors() : [];
    return `${errors.map((e) => `<div class="err">${esc(e)}</div>`).join("")}
      ${this._error ? `<div class="err">${esc(this._error)}</div>` : ""}
      <div class="btns end">
        ${this._dirty ? '<span class="dirty">Neuložené změny</span>' : ""}
        <button class="btn" data-action="discard" ${this._dirty ? "" : "disabled"}>Zahodit změny</button>
        <button class="btn primary" data-action="save" ${this._dirty && !this._busy ? "" : "disabled"}>Uložit program</button>
      </div>`;
  }

  // Překreslí osu a tlačítka uložení, editor nechá být (ať se v něm dá dál psát).
  _renderLive() {
    const tl = this.shadowRoot.getElementById("tl");
    const save = this.shadowRoot.getElementById("save");
    if (tl) tl.innerHTML = this._renderTimeline();
    if (save) save.innerHTML = this._renderSave();
  }

  // ------------------------------------------------------------ události

  _onClick(e) {
    const el = e.target.closest("[data-action]");
    if (!el || el.disabled) return;
    const action = el.dataset.action;
    const i = Number(el.dataset.i);
    const key = this._sel;
    const [min, max] = this._range;

    switch (action) {
      case "toggle": {
        const on = this._hass.states[this._config.switch].state === "on";
        this._call("switch", on ? "turn_off" : "turn_on", { entity_id: this._config.switch });
        return;
      }
      case "mode":
        this._draft.mode = el.dataset.mode;
        // Přepnutí tam a zpět bez jiných úprav není neuložená změna.
        this._dirty = JSON.stringify(this._draft) !== JSON.stringify(this._pickPrograms(this._schedule));
        this._sel = null;
        break;
      case "select":
        this._sel = this._sel === el.dataset.key ? null : el.dataset.key;
        break;
      case "dec":
      case "inc": {
        const p = clone(this._program(key));
        p[i].temp = Math.min(max, Math.max(min, p[i].temp + (action === "inc" ? STEP : -STEP)));
        this._setProgram(key, p);
        break;
      }
      case "del": {
        const p = clone(this._program(key));
        p.splice(i, 1);
        this._setProgram(key, p);
        break;
      }
      case "add":
        this._setProgram(key, this._withNewTransition(this._program(key)));
        break;
      case "copy":
        this._copy(key, el.dataset.target);
        break;
      case "paste-tpl":
        this._draft.week[key] = clone(this._draft.templates[el.dataset.tpl]);
        this._dirty = true;
        break;
      case "fill-week":
        DAYS.forEach((d, idx) => {
          this._draft.week[d] = clone(this._draft.templates[idx < 5 ? "workday" : "freeday"]);
        });
        this._dirty = true;
        break;
      case "discard":
        this._draft = this._pickPrograms(this._schedule);
        this._dirty = false;
        this._error = "";
        this._showErrors = false;
        break;
      case "save":
        this._save();
        return;
      case "vac-open":
        this._vac = this._vacationForm();
        break;
      case "vac-close":
        this._vac = null;
        break;
      case "away-dec":
      case "away-inc":
        this._vac.away = Math.min(max, Math.max(min, this._vac.away + (action === "away-inc" ? STEP : -STEP)));
        break;
      case "vac-save":
        this._saveVacation();
        return;
      case "vac-cancel":
        this._cancelVacation();
        return;
      default:
        return;
    }
    this._render();
  }

  _onChange(e) {
    const el = e.target;
    const field = el.dataset.field;
    if (!field) return;
    if (field === "time") {
      // Jen uložit hodnotu na její místo. Žádné řazení ani kontrola – to až při uložení.
      const p = clone(this._program(this._sel));
      p[Number(el.dataset.i)].time = el.value;
      this._setProgram(this._sel, p);
      this._renderLive();
      return;
    } else if (field === "vac-type") {
      this._vac.type = el.value;
    } else if (field === "vac-start") {
      this._vac.start = el.value;
      return; // bez překreslení, ať se dá dál psát
    } else if (field === "vac-end") {
      this._vac.end = el.value;
      return;
    } else if (field === "vac-noend") {
      this._vac.noEnd = el.checked;
    }
    this._render();
  }

  // ------------------------------------------------------------ úpravy programu

  _withNewTransition(program) {
    if (program.some((t) => !validTime(t.time))) return clone(program); // nejdřív dopsat rozepsaný čas
    const p = sortProgram(program);
    // Nový přechod doprostřed nejdelšího úseku, zaokrouhleno na čtvrthodinu.
    let best = 0, bestLen = -1;
    p.forEach((t, i) => {
      const len = (i + 1 < p.length ? toMin(p[i + 1].time) : 1440) - toMin(t.time);
      if (len > bestLen) [best, bestLen] = [i, len];
    });
    const at = Math.round((toMin(p[best].time) + bestLen / 2) / 15) * 15;
    if (at <= toMin(p[best].time) || at >= 1440) return p;
    p.splice(best + 1, 0, { time: toTime(at), temp: p[best].temp });
    return p;
  }

  _copy(key, target) {
    const p = this._program(key);
    const targets = {
      weekdays: ["mon", "tue", "wed", "thu", "fri"],
      weekend: ["sat", "sun"],
      all: DAYS,
      workday: ["workday"],
      freeday: ["freeday"],
    }[target];
    targets.forEach((t) => {
      if (t !== key) this._setProgram(t, clone(p));
    });
  }

  async _save() {
    this._error = "";
    this._showErrors = true;
    if (this._errors().length) {
      this._render();
      return;
    }
    // Teprve teď se přechody seřadí podle času.
    DAYS.forEach((d) => (this._draft.week[d] = sortProgram(this._draft.week[d])));
    Object.keys(TPL_NAME).forEach((t) => (this._draft.templates[t] = sortProgram(this._draft.templates[t])));
    this._busy = true;
    this._render();
    try {
      await this._hass.callService("program_topeni", "set_schedule", clone(this._draft));
      this._dirty = false;
      this._showErrors = false;
    } catch (err) {
      this._error = `Uložení se nepovedlo: ${err.message || err}`;
    }
    this._busy = false;
    this._render();
  }

  // ------------------------------------------------------------ dovolená

  _vacationForm() {
    const v = this._schedule.vacation;
    if (v) {
      const start = new Date(v.start);
      const end = v.end ? new Date(v.end) : new Date(start.getTime() + 7 * 86400000);
      return { type: v.type, start: toLocalInput(start), end: toLocalInput(end), noEnd: !v.end, away: this._schedule.away_temp, error: "" };
    }
    const start = new Date();
    start.setMinutes(0, 0, 0);
    start.setHours(start.getHours() + 1);
    const end = new Date(start.getTime() + 7 * 86400000);
    return { type: "away", start: toLocalInput(start), end: toLocalInput(end), noEnd: false, away: this._schedule.away_temp, error: "" };
  }

  async _saveVacation() {
    const f = this._vac;
    f.error = "";
    if (!f.start) f.error = "Zadejte začátek dovolené.";
    else if (!f.noEnd && !f.end) f.error = "Zadejte konec dovolené, nebo zaškrtněte Bez konce.";
    else if (!f.noEnd && new Date(f.end) <= new Date(f.start)) f.error = "Konec musí být po začátku.";
    else if (!f.noEnd && new Date(f.end) <= new Date()) f.error = "Konec dovolené je v minulosti.";
    if (f.error) {
      this._render();
      return;
    }
    const data = { type: f.type, start: `${f.start.replace("T", " ")}:00` };
    if (!f.noEnd) data.end = `${f.end.replace("T", " ")}:00`;
    if (f.type === "away") data.away_temp = f.away;
    this._busy = true;
    try {
      await this._hass.callService("program_topeni", "set_vacation", data);
      this._vac = null;
    } catch (err) {
      f.error = `Uložení se nepovedlo: ${err.message || err}`;
    }
    this._busy = false;
    this._render();
  }

  async _cancelVacation() {
    try {
      await this._hass.callService("program_topeni", "cancel_vacation", {});
      this._vac = null;
    } catch (err) {
      this._vac.error = `Zrušení se nepovedlo: ${err.message || err}`;
    }
    this._render();
  }

  async _call(domain, service, data) {
    try {
      await this._hass.callService(domain, service, data);
    } catch (err) {
      this._error = `${err.message || err}`;
      this._render();
    }
  }
}

if (!customElements.get("program-topeni-card")) {
  customElements.define("program-topeni-card", ProgramTopeniCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "program-topeni-card",
    name: "Program topení",
    description: "Týdenní program termostatu, šablony pracovní a volný den, dovolená.",
    preview: false,
  });
}

"use strict";
const $ = (id) => document.getElementById(id);
const state = {
  root: "", episodes: [], platforms: [], selectedId: null,
  runId: null, pollTimer: null, parallel: true,
  loginToastShownFor: null,
  included: null,          // Set<platformId>: platforms taking part in filling (independent of the edit selection)
  detail: null,            // episode detail returned by /api/episode
  detailPid: null, detailValues: null, detailInitial: null,
  drafts: {},              // pid -> {values, initial} unsaved drafts (kept across platform switches)
  fillToastShownFor: null,
};

/* Platform letter-avatar colors (solid block + initial, no external images/logos) */
const PLATFORM_STYLE = {
  douyin:      ["抖", "#161823"], xiaohongshu: ["红", "#ff2442"],
  shipinhao:   ["视", "#07c160"], bilibili:    ["B",  "#00a1d6"],
  kuaishou:    ["快", "#ff4906"], weibo:       ["微", "#e6162d"],
  zhihu:       ["知", "#0066ff"], xigua:       ["西", "#fe2c55"],
  youtube:     ["Y",  "#ff0000"], tiktok:      ["T",  "#010101"],
  x:           ["X",  "#000000"], instagram:   ["I",  "#c13584"],
  facebook:    ["f",  "#1877f2"],
};
const avatar = (p, cls = "") => {
  const [letter, color] = (p.letter && p.color)
    ? [p.letter, p.color]
    : (PLATFORM_STYLE[p.id] || [(p.name || "?").slice(0, 1), "#6f6c63"]);
  return `<span class="avatar ${cls}" style="background:linear-gradient(160deg, color-mix(in srgb, ${color} 62%, white), ${color} 58%, color-mix(in srgb, ${color} 82%, black))">${esc(letter)}</span>`;
};
const platformColor = (p) => p.color || (PLATFORM_STYLE[p.id] || [])[1] || "#6f6c63";

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const res = await fetch(path, opts);
  return res.json();
}
const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const selectedPlatforms = () =>
  state.platforms.filter((p) => state.included && state.included.has(p.id)).map((p) => p.id);
const currentEpisode = () => state.episodes.find((e) => e.id === state.selectedId);

/* Persisted preferences (localStorage): theme / fill mode / mode / debug log */
const PREF_PREFIX = "onefish-";
function loadPref(key, fallback) {
  try { return localStorage.getItem(PREF_PREFIX + key) ?? fallback; }
  catch (e) { return fallback; }
}
function savePref(key, value) {
  try { localStorage.setItem(PREF_PREFIX + key, value); } catch (e) {}
}

/* ------------------------------------------------------------ toast */
function toast(message, kind = "", ms = 4200) {
  const el = document.createElement("div");
  el.className = "toast" + (kind ? " " + kind : "");
  el.textContent = message;
  $("toasts").appendChild(el);
  setTimeout(() => {
    el.classList.add("leaving");
    setTimeout(() => el.remove(), 280);
  }, ms);
}
const toastError = (m) => toast(m, "error", 6000);

/* ------------------------------------------------------------ rendering */
function renderState(data) {
  state.root = data.root || "";
  state.episodes = data.episodes || [];
  state.platforms = data.platforms || state.platforms;
  $("root-name").textContent = data.root_name || "（未设置）";
  $("root-path").textContent = state.root ||
    "未设置";
  if (state.root) $("root-input").value = state.root;
  const pw = data.playwright || {};
  $("pw-pill").textContent = pw.available ? "Playwright 可用" : "Playwright 未安装";
  $("playwright-note").textContent = pw.available
    ? "填写时打开浏览器。"
    : (pw.message || "");
  if (!state.episodes.find((e) => e.id === state.selectedId)) {
    state.selectedId = state.episodes.length ? state.episodes[0].id : null;
  }
  if (!state.included) {
    state.included = new Set(state.platforms.filter((p) => p.default).map((p) => p.id));
  }
  renderEpisodes();
  renderPlatforms();
  renderCurrent();
  loadHistory();
  loadDetail();
}

function renderEpisodes() {
  const box = $("episode-list");
  if (!state.episodes.length) {
    box.innerHTML = `<p class="hint">${state.root ? "没有找到期。" : "选择根目录后显示各期。"}</p>`;
    return;
  }
  box.innerHTML = state.episodes.map((ep) => `
    <div class="episode ${ep.id === state.selectedId ? "selected" : ""}" data-id="${esc(ep.id)}"
         role="button" tabindex="0" title="${esc(ep.path)}">
      <div class="name">${esc(ep.title || ep.name)}</div>
      <div class="meta">${ep.is_root ? "（根目录）" : esc(ep.name)} · ${esc((ep.mtime_text || "").slice(5, 16))}</div>
      <div class="chips">
        <span class="chip ${ep.video ? "ok" : "bad"}">${ep.video ? "有视频" : "无视频"}</span>
        <span class="chip ${ep.meta_source ? "" : "bad"}">${ep.meta_source ? esc(ep.meta_source) : "无元数据"}</span>
        ${ep.schedule ? '<span class="chip">定时</span>' : ""}
      </div>
    </div>`).join("");
  const pick = (el) => {
    if (el.dataset.id === state.selectedId) return;
    state.selectedId = el.dataset.id;
    state.detail = null;
    state.drafts = {};
    state.detailValues = null;
    $("validate-result").innerHTML = "";
    renderEpisodes(); renderCurrent(); renderPlatforms();
    loadDetail();
  };
  box.querySelectorAll(".episode").forEach((el) => {
    el.addEventListener("click", () => pick(el));
    el.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(el); }
    });
  });
}

function platformHint(p) {
  const parts = [];
  if (p.covers && p.covers.length)
    parts.push("封面" + p.covers.map((c) => c.replace("x", ":")).join("+"));
  if (p.title_limit) parts.push(`标题≤${p.title_limit}`);
  else if (p.body_limit) parts.push(`文案≤${p.body_limit}`);
  return parts.join(" · ") || "无封面要求";
}

function readinessBadge(pid) {
  const r = state.detail && state.detail.readiness[pid];
  if (!r) return '<span class="ready-badge pending">读取中</span>';
  if (r.ready) return '<span class="ready-badge ok">就绪</span>';
  const first = r.issues[0];
  const label = first.kind === "title" || first.kind === "short_title"
    ? "标题待改" : first.kind === "cover" ? "缺封面"
    : first.kind === "upload" ? "无视频" : `${r.issues.length} 项待处理`;
  return `<span class="ready-badge bad" title="${esc(r.issues.map((i) => i.label + "：" + i.note).join("\n"))}">${esc(label)}</span>`;
}
const draftDirty = (pid) => {
  const d = pid === state.detailPid
    ? { values: state.detailValues, initial: state.detailInitial }
    : state.drafts[pid];
  return !!(d && d.values && JSON.stringify(d.values) !== d.initial);
};

function renderPlatforms() {
  if (!state.platforms.length) return;
  const groups = {};
  state.platforms.forEach((p) => { (groups[p.group] = groups[p.group] || []).push(p); });
  $("platform-groups").innerHTML = Object.entries(groups).map(([group, ps]) => `
    <div class="group-name">${esc(group)}平台 <span class="group-count">${String(ps.length).padStart(2, "0")}</span></div>
    <div class="platform-rows">${ps.map((p) => {
      const on = state.included.has(p.id);
      const r = state.detail && state.detail.readiness[p.id];
      const preview = r && r.preview ? r.preview : "无文案";
      const custom = state.detail && state.detail.overrides.includes(p.id);
      return `
      <div class="prow ${on ? "on" : ""} ${state.detailPid === p.id ? "selected" : ""}"
           data-pid="${esc(p.id)}" role="button" tabindex="0"
           title="${esc(p.name)}">
        ${avatar(p)}
        <span class="prow-main min0">
          <span class="prow-line1">
            <span class="pname">${esc(p.name)}</span>
            <span class="phint">${esc(platformHint(p))}</span>
            ${custom ? '<span class="ready-badge custom">单独文案</span>' : ""}
            ${draftDirty(p.id) ? '<span class="draft-dot" title="未保存"></span>' : ""}
          </span>
          <span class="prow-preview">${esc(preview)}</span>
        </span>
        ${readinessBadge(p.id)}
        <button type="button" class="include-toggle ${on ? "on" : ""}" data-include="${esc(p.id)}"
                title="${on ? "已选" : "未选"}"
                aria-label="${esc(p.name)}">${on ? "✓" : ""}</button>
      </div>`;
    }).join("")}
    </div>`).join("");
  $("platform-groups").querySelectorAll(".prow").forEach((el) => {
    el.addEventListener("click", (e) => {
      if (e.target.closest("[data-include]")) return;
      selectPlatform(el.dataset.pid);
    });
    el.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectPlatform(el.dataset.pid); }
    });
  });
  $("platform-groups").querySelectorAll("[data-include]").forEach((btn) =>
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const pid = btn.dataset.include;
      state.included.has(pid) ? state.included.delete(pid) : state.included.add(pid);
      renderPlatforms();
      if (state.detailPid === pid) renderDetailInclude();
    }));
  renderSelectedCount();
}

function renderSelectedCount() {
  const n = selectedPlatforms().length;
  $("selected-count").textContent = `已选 ${n} / ${state.platforms.length}`;
}

function fmtDuration(sec) {
  if (!sec && sec !== 0) return "";
  const m = Math.floor(sec / 60), s = Math.round(sec % 60);
  return m ? `${m}分${String(s).padStart(2, "0")}秒` : `${s}秒`;
}

function renderAssets() {
  const box = $("assets-strip");
  const ep = currentEpisode();
  if (!ep) {
    box.innerHTML = '<button class="linklike" id="btn-sample-empty">载入示例</button>';
    $("btn-sample-empty").addEventListener("click", () => $("btn-sample").click());
    return;
  }
  const d = state.detail;
  if (!d) { box.innerHTML = '<span class="assets-loading">读取中…</span>'; return; }
  const v = d.assets.video;
  const coverTiles = d.assets.covers.filter((c) => c.ratio !== "any").map((c) => `
    <figure class="asset-cover ratio-${c.ratio} ${c.url ? "" : "missing"}"
            title="${c.url ? esc(c.name) : "缺 cover-" + c.ratio + ".jpg"}">
      ${c.url ? `<img src="${esc(c.url)}" alt="封面 ${c.ratio.replace("x", ":")}">`
              : `<span class="asset-missing">缺封面<br>${c.ratio.replace("x", ":")}</span>`}
      <figcaption>${c.ratio.replace("x", ":")}</figcaption>
    </figure>`).join("");
  box.innerHTML = `
    <div class="asset-video">
      <span class="asset-video-icon"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><rect x="2.5" y="5" width="15" height="14" rx="3"/><path d="M17.5 10.5 21.5 8v8l-4-2.5" fill="currentColor" stroke="none"/></svg></span>
      <span class="min0">
        <span class="asset-video-name">${v ? esc(v.name) : "无视频文件"}</span>
        <span class="asset-video-meta">${v
          ? esc(v.size_text) + (v.duration ? " · " + fmtDuration(v.duration) : "")
          : ".mp4 / .mov"}</span>
      </span>
      <span class="chip ${d.meta.source ? "" : "bad"}">${d.meta.source ? esc(d.meta.source) : "无元数据"}</span>
    </div>
    <div class="asset-meta">
      <div class="asset-meta-label">文案</div>
      <div class="asset-tags">${(d.meta.tags || []).length
        ? d.meta.tags.map((t) => `<span class="tag-chip static">#${esc(t)}</span>`).join("")
        : '<span class="muted">无标签</span>'}</div>
      <div class="asset-decl">${[
        d.meta.declarations && d.meta.declarations.original ? "原创" : "",
        d.meta.declarations && d.meta.declarations.ai_generated ? "AI 生成" : "",
        d.meta.category ? "分区 " + d.meta.category : "",
        d.meta.schedule ? "定时 " + d.meta.schedule : "",
      ].filter(Boolean).map(esc).join(" · ") || "—"}</div>
    </div>
    <div class="asset-covers">${coverTiles}</div>`;
}

function renderCurrent() {
  const ep = currentEpisode();
  $("cur-name").textContent = ep ? (ep.title || ep.name)
    : state.root ? "没有找到期" : "未选择根目录";
  $("cur-path").textContent = ep ? ep.path
    : "每期一个文件夹：视频、封面、publish.json 或 metadata.md（旧名 发布素材.md 也可）。";
  $("schedule-note").textContent = ep && ep.schedule
    ? `定时 ${ep.schedule}`
    : "未设定时";
  renderAssets();
}

async function loadDetail() {
  if (state.selectedId === null) { state.detail = null; renderAssets(); return; }
  const forId = state.selectedId;
  const data = await api(`/api/episode?episode_id=${encodeURIComponent(forId)}`);
  if (state.selectedId !== forId) return;   // episode switched meanwhile; drop the stale result
  if (!data.ok) { toastError(data.message); return; }
  state.detail = data;
  renderAssets();
  if (!state.detailPid || !state.platforms.find((p) => p.id === state.detailPid)) {
    const first = state.platforms.find((p) => state.included.has(p.id)) || state.platforms[0];
    state.detailPid = first ? first.id : null;
    state.detailValues = null;
  }
  if (state.detailPid && !state.detailValues) initDetailValues(state.detailPid);
  renderPlatforms();
  renderDetail();
}

/* Segmented control (fill mode) */
function bindSegmented(id, onChange) {
  const box = $(id);
  box.querySelectorAll("button").forEach((btn) =>
    btn.addEventListener("click", () => {
      box.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === btn));
      onChange(btn.dataset.value);
    }));
}
bindSegmented("seg-parallel", (v) => {
  state.parallel = v === "parallel";
  savePref("parallel", v);
});

/* ------------------------------------------------------------ actions */
async function refresh() { renderState(await api("/api/state")); }

$("btn-refresh").addEventListener("click", async () => {
  await refresh();
  toast("已刷新");
});
$("btn-choose").addEventListener("click", () => {
  const ed = $("root-editor");
  ed.classList.toggle("hidden");
  if (!ed.classList.contains("hidden")) $("root-input").focus();
});
$("btn-root-save").addEventListener("click", async () => {
  const data = await api("/api/root", { path: $("root-input").value.trim() });
  if (!data.ok) return toastError(data.message);
  $("root-editor").classList.add("hidden");
  renderState(data);
  toast(`已扫描 ${data.episodes.length} 期`, "success");
});
$("root-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") $("btn-root-save").click();
});
$("btn-sample").addEventListener("click", async () => {
  const data = await api("/api/make-sample", {});
  if (!data.ok) return toastError(data.message);
  $("root-editor").classList.add("hidden");
  renderState(data);
  toast("已载入示例", "success");
});
$("btn-select-all").addEventListener("click", () => {
  state.platforms.forEach((p) => state.included.add(p.id));
  renderPlatforms();
});
$("btn-select-none").addEventListener("click", () => {
  state.included.clear();
  renderPlatforms();
});

function openSheet(title) {
  $("sheet-title").textContent = title;
  $("sheet").classList.remove("hidden");
  requestAnimationFrame(() => $("sheet").classList.add("open"));
}
function closeSheet() {
  $("sheet").classList.remove("open");
  setTimeout(() => $("sheet").classList.add("hidden"), 200);
}
$("btn-sheet-back").addEventListener("click", closeSheet);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("sheet").classList.contains("hidden") &&
      $("settings-modal").classList.contains("hidden")) closeSheet();
});
function showSheetSection(id) {
  ["progress-section", "links-card", "validate-card"].forEach((x) =>
    $(x).classList.toggle("hidden", x !== id));
}

$("btn-validate").addEventListener("click", async () => {
  if (state.selectedId === null) return toastError("未选择内容");
  const data = await api("/api/validate",
    { episode_id: state.selectedId, platforms: selectedPlatforms() });
  if (!data.ok) return toastError(data.message);
  const mark = { ok: "✓", warn: "!", error: "✗" };
  $("validate-result").innerHTML = '<div class="checks">' + data.checks.map((c) => `
    <div class="item"><span class="mark-${c.level}">${mark[c.level]}</span>
      <div class="min0"><strong>${esc(c.label)}</strong>
      ${c.detail ? `<div class="detail">${esc(c.detail)}</div>` : ""}</div></div>`).join("") + "</div>";
  showSheetSection("validate-card");
  openSheet("文件检查");
  const errors = data.checks.filter((c) => c.level === "error").length;
  const warns = data.checks.filter((c) => c.level === "warn").length;
  toast(errors ? `${errors} 项错误，${warns} 项提醒`
               : warns ? `${warns} 项提醒` : "无问题",
        errors ? "error" : "success");
});

function renderRun(run) {
  $("progress-section").classList.remove("hidden");
  $("progress-title").textContent = run.episode_name || "登录状态";
  const time = run.finished_at ? run.finished_at.slice(11, 19) : "";
  $("progress-state").classList.remove("hidden");
  $("progress-state").textContent =
    run.status === "running" ? "填写中…" : `已结束 · ${time}`;
  $("btn-fill").disabled = run.status === "running";
  const mark = { done: "✓", skip: "–", fail: "✗" };
  $("progress-cards").innerHTML = run.platforms.map((card) => {
    const p = state.platforms.find((x) => x.id === card.id) || { id: card.id, name: card.name };
    const cls = card.status === "待发布" ? "done"
              : card.status === "失败" ? "failed"
              : card.status === "填写中" ? "running" : "";
    return `
    <div class="platform-card ${cls}">
      <div class="head">
        ${avatar(p)}
        <span class="pname">${esc(card.name)}</span>
        <span class="status ${esc(card.status)}">${esc(card.status)}</span>
        <span class="btns">
          <button class="btn ghost small" data-view="${esc(card.id)}">查看</button>
          <button class="btn ghost small" data-retry="${esc(card.id)}">重试</button>
        </span>
      </div>
      <div class="steps">${card.steps.map((s) => `
        <div class="step ${s.status}">
          <span class="mark">${mark[s.status]}</span>
          <div class="min0">${esc(s.label)}${s.status === "skip" ? " · 跳过" : ""}
            ${s.note ? `<div class="note">${esc(s.note)}</div>` : ""}</div>
        </div>`).join("")}
      </div>
    </div>`;
  }).join("");
  $("progress-cards").querySelectorAll("[data-view]").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const data = await api("/api/view", { platform: btn.dataset.view });
      toast(data.message, data.ok ? "" : "error");
    }));
  $("progress-cards").querySelectorAll("[data-retry]").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const data = await api("/api/retry", { run_id: run.id, platform: btn.dataset.retry });
      if (!data.ok) return toastError(data.message);
      toast("重试中");
      pollRun(run.id);
    }));
  if ($("opt-debug").checked || run.log.length) {
    $("log-card").classList.remove("hidden");
    const problems = run.log.filter((l) => l.includes("✗")).length;
    $("log-summary").textContent =
      `${run.log.length} 条，${problems} 条问题`;
    $("log-body").textContent = run.log.join("\n");
  }
  if (run.kind === "login" && run.status !== "running" &&
      state.loginToastShownFor !== run.id) {
    state.loginToastShownFor = run.id;
    const lines = Object.entries(run.login_results || {}).map(([pid, r]) => {
      const p = state.platforms.find((x) => x.id === pid);
      return `${p ? p.name : pid}：${r.logged_in === null ? "未知" : r.logged_in ? "已登录" : "未登录"}`;
    });
    if (lines.length) toast(lines.join("\n"), "", 9000);
  }
  if (run.kind === "fill" && run.status !== "running" && run.finished_at &&
      state.fillToastShownFor !== run.id + run.finished_at) {
    state.fillToastShownFor = run.id + run.finished_at;
    const ok = run.platforms.filter((c) => c.status === "待发布").length;
    const bad = run.platforms.filter((c) => c.status === "失败").length;
    toast(bad ? `${ok} 个待发布，${bad} 个失败` : `${ok} 个待发布`,
          bad ? "error" : "success", 7000);
  }
}

function pollRun(runId) {
  state.runId = runId;
  clearInterval(state.pollTimer);
  const tick = async () => {
    const data = await api(`/api/run?id=${encodeURIComponent(runId)}`);
    if (!data.ok) { clearInterval(state.pollTimer); return; }
    renderRun(data.run);
    if (data.run.status !== "running") {
      clearInterval(state.pollTimer);
      $("btn-fill").disabled = false;
      loadHistory();
    }
  };
  tick();
  state.pollTimer = setInterval(tick, 600);
}

$("btn-fill").addEventListener("click", async () => {
  if (state.selectedId === null) return toastError("未选择内容");
  const platforms = selectedPlatforms();
  if (!platforms.length) return toastError("未选择平台");
  if (!confirm("将打开浏览器填写各平台上传页，不点击发布。继续？")) return;
  const data = await api("/api/fill", {
    episode_id: state.selectedId, platforms,
    parallel: state.parallel, debug: $("opt-debug").checked,
  });
  if (!data.ok) return toastError(data.message);
  showSheetSection("progress-section");
  openSheet("填写");
  pollRun(data.run_id);
});

$("btn-login").addEventListener("click", async () => {
  const platforms = selectedPlatforms();
  if (!platforms.length) return toastError("未选择平台");
  const data = await api("/api/check-login", { platforms });
  if (!data.ok) return toastError(data.message);
  toast("检查中…");
  showSheetSection("progress-section");
  openSheet("登录状态");
  pollRun(data.run_id);
});

/* ------------------------------------------------------------ report links */
$("btn-links").addEventListener("click", async () => {
  if (state.selectedId === null) return toastError("未选择内容");
  const data = await api(`/api/links?episode_id=${encodeURIComponent(state.selectedId)}`);
  const links = data.links || {};
  $("links-form").innerHTML = state.platforms.map((p) => `
    <div class="link-row">
      ${avatar(p)}
      <span class="pname">${esc(p.name)}</span>
      <input type="text" class="link-input" data-platform="${esc(p.id)}" spellcheck="false"
        placeholder="${esc(p.name)}链接" value="${esc((links[p.id] || {}).url || "")}">
    </div>`).join("");
  renderSavedLinks(links);
  showSheetSection("links-card");
  openSheet("发布链接");
});

function renderSavedLinks(links) {
  const entries = Object.entries(links || {});
  $("links-saved").innerHTML = entries.length
    ? entries.map(([pid, v]) => {
        const p = state.platforms.find((x) => x.id === pid);
        return `<div class="muted">${esc(p ? p.name : pid)}：
          <a href="${esc(v.url)}" target="_blank" rel="noopener">${esc(v.url)}</a>
          （${esc((v.saved_at || "").replace("T", " ").slice(0, 19))}）</div>`;
      }).join("")
    : '<p class="hint">暂无链接</p>';
}

$("btn-links-save").addEventListener("click", async () => {
  const links = {};
  document.querySelectorAll(".link-input").forEach((el) => {
    if (el.value.trim()) links[el.dataset.platform] = el.value.trim();
  });
  const data = await api("/api/links", { episode_id: state.selectedId, links });
  if (!data.ok) return toastError(data.message);
  renderSavedLinks(data.links);
  loadHistory();
  toast("已保存", "success");
});

/* ------------------------------------------------------------ log/history */
$("btn-copy-log").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText($("log-body").textContent);
    toast("已复制", "success");
  } catch { toastError("复制失败"); }
});
$("btn-toggle-log").addEventListener("click", () => {
  const body = $("log-body");
  body.classList.toggle("hidden");
  $("btn-toggle-log").textContent = body.classList.contains("hidden") ? "展开" : "收起";
});

async function loadHistory() {
  const data = await api("/api/history");
  const list = (data.history || []).slice(0, 20);
  $("history-list").innerHTML = list.length ? list.map((h) => {
    const when = (h.started_at || "").replace("T", " ").slice(0, 19);
    if (h.kind === "links") {
      return `<div class="history-item"><span class="when">${esc(when)}</span>
        · 链接 · ${esc(h.episode_name || "")}
        <div class="summary">${Object.keys(h.links || {}).length} 个链接</div></div>`;
    }
    const summary = (h.platforms || []).map((p) => `${p.name} ${p.status}`).join(" · ");
    return `<div class="history-item"><span class="when">${esc(when)}</span>
      · 填写 · ${esc(h.episode_name || "")}
      <div class="summary">${esc(summary)}</div></div>`;
  }).join("") : '<p class="hint">暂无记录</p>';
}
$("btn-history").addEventListener("click", async () => {
  await loadHistory();
  toast("已刷新");
});
$("btn-history-toggle").addEventListener("click", () => {
  const block = $("history-block");
  block.classList.toggle("hidden");
  $("btn-history-toggle").textContent =
    block.classList.contains("hidden") ? "历史记录" : "收起";
  if (!block.classList.contains("hidden")) loadHistory();
});

/* ------------------------------------------------------------ platform detail drawer */
const getPath = (obj, key) => key.split(".").reduce((o, k) => (o == null ? o : o[k]), obj);

function fieldValue(pid, field) {
  const resolved = (state.detail && state.detail.resolved[pid]) || {};
  let v = getPath(resolved, field.key);
  if (field.key === "chapters") v = !!(v && String(v).trim());
  if (field.type === "toggle") return !!v;
  if (field.type === "chips") return Array.isArray(v) ? [...v] : [];
  if (field.type === "datetime") {
    if (!v) return "";
    const m = String(v).match(/(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/);
    return m ? `${m[1]}T${m[2]}` : "";
  }
  return v == null ? "" : String(v);
}

function initDetailValues(pid) {
  const p = state.platforms.find((x) => x.id === pid);
  const draft = state.drafts[pid];
  if (draft) {
    state.detailValues = draft.values;
    state.detailInitial = draft.initial;
    return;
  }
  state.detailValues = {};
  p.fields.forEach((f) => { if (f.type !== "cover") state.detailValues[f.key] = fieldValue(pid, f); });
  state.detailInitial = JSON.stringify(state.detailValues);
}

function stashDraft() {
  if (state.detailPid && state.detailValues) {
    state.drafts[state.detailPid] =
      { values: state.detailValues, initial: state.detailInitial };
  }
}

function selectPlatform(pid) {
  if (!state.detail) { toast("读取中…"); loadDetail(); return; }
  if (pid === state.detailPid) return;
  stashDraft();
  state.detailPid = pid;
  initDetailValues(pid);
  renderPlatforms();
  renderDetail();
}

const detailDirty = () =>
  state.detailValues && JSON.stringify(state.detailValues) !== state.detailInitial;

function counterHtml(field, value) {
  if (!field.limit) return "";
  const n = [...String(value || "")].length;
  return `<span class="counter ${n > field.limit ? "over" : ""}" data-counter="${esc(field.key)}">${n} / ${field.limit}</span>`;
}

function coverSlotHtml(ratio) {
  const c = state.detail.assets.covers.find((x) => x.ratio === ratio);
  const pretty = ratio.replace("x", ":");
  if (c && c.url) {
    return `<figure class="cover-slot ratio-${ratio}">
      <img src="${esc(c.url)}" alt="封面 ${pretty}">
      <figcaption><span>${pretty}</span><span class="cover-name">${esc(c.name)}</span></figcaption>
    </figure>`;
  }
  return `<figure class="cover-slot ratio-${ratio} missing">
    <span class="cover-missing-icon"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="5" width="18" height="14" rx="2.5"/><circle cx="9" cy="10" r="1.6"/><path d="m5 17 4.5-4.5 3 3L16 12l3 3"/></svg></span>
    <span class="cover-missing-text">缺 cover-${ratio}.jpg</span>
    <figcaption><span>${pretty}</span><span class="cover-name">缺失</span></figcaption>
  </figure>`;
}

function fieldHtml(p, f) {
  const v = state.detailValues[f.key];
  const head = `<div class="field-head"><label for="df-${esc(f.key)}">${esc(f.label)}</label>
    ${counterHtml(f, v)}</div>`;
  const help = f.help ? `<p class="field-help">${esc(f.help)}</p>` : "";
  if (f.type === "cover") {
    return `<div class="field"><div class="field-head"><label>${esc(f.label)}</label></div>
      <div class="cover-slots">${f.ratios.map(coverSlotHtml).join("")}</div>${help}</div>`;
  }
  if (f.type === "text") {
    return `<div class="field">${head}
      <input type="text" id="df-${esc(f.key)}" data-field="${esc(f.key)}"
             value="${esc(v)}" placeholder="${esc(f.placeholder)}" spellcheck="false">${help}</div>`;
  }
  if (f.type === "textarea") {
    return `<div class="field">${head}
      <textarea id="df-${esc(f.key)}" data-field="${esc(f.key)}" rows="${f.limit && f.limit <= 300 ? 3 : 5}"
        placeholder="${esc(f.placeholder)}">${esc(v)}</textarea>${help}</div>`;
  }
  if (f.type === "chips") {
    const chips = v.map((t) => `<span class="tag-chip">${f.key === "tags" && ["douyin","xiaohongshu","shipinhao","kuaishou","weibo","zhihu","tiktok","instagram"].includes(p.id) ? "#" : ""}${esc(t)}
      <button type="button" data-remove-chip="${esc(t)}" aria-label="删除 ${esc(t)}">×</button></span>`).join("");
    return `<div class="field">${head}
      <div class="chips-editor" data-chips="${esc(f.key)}">${chips}
        <input type="text" class="chip-input" data-chip-input="${esc(f.key)}"
               placeholder="添加" spellcheck="false">
      </div>${help}</div>`;
  }
  if (f.type === "select") {
    const opts = [...f.options];
    if (v && !opts.some((o) => o.value === v)) opts.push({ value: v, label: v + "（当前值）" });
    return `<div class="field field-row">
      <div class="field-main"><label for="df-${esc(f.key)}">${esc(f.label)}</label>${help}</div>
      <div class="select-wrap"><select id="df-${esc(f.key)}" data-field="${esc(f.key)}">
        ${opts.map((o) => `<option value="${esc(o.value)}" ${o.value === v ? "selected" : ""}>${esc(o.label)}</option>`).join("")}
      </select></div></div>`;
  }
  if (f.type === "toggle") {
    return `<div class="field field-toggle">
      <div class="min0"><label>${esc(f.label)}</label>${help}</div>
      <span class="switch"><input type="checkbox" data-field="${esc(f.key)}" ${v ? "checked" : ""}><span class="track"></span></span>
    </div>`;
  }
  if (f.type === "datetime") {
    return `<div class="field field-row">
      <div class="field-main"><label for="df-${esc(f.key)}">${esc(f.label)}</label>${help}</div>
      <input type="datetime-local" id="df-${esc(f.key)}" data-field="${esc(f.key)}" value="${esc(v)}"></div>`;
  }
  return "";
}


/* Fields grouped macOS Settings-style, inset grouped */
function groupedFieldsHtml(p) {
  const bucket = (f) =>
    f.type === "cover" ? "封面"
    : f.type === "datetime" ? "定时"
    : (f.type === "toggle" || f.key.startsWith("declarations") ||
       ["privacy", "save_permission", "chapters"].includes(f.key)) ? "声明"
    : "文案";
  const order = ["文案", "封面", "声明", "定时"];
  return order.map((title) => {
    const fs = p.fields.filter((f) => bucket(f) === title);
    if (!fs.length) return "";
    return `<section class="form-section">
      <h3 class="form-section-title">${title}</h3>
      <div class="form-group">${fs.map((f) => fieldHtml(p, f)).join("")}</div>
    </section>`;
  }).join("");
}

function renderDetailInclude() {
  const el = $("detail-include");
  if (!el || !state.detailPid) return;
  const on = state.included.has(state.detailPid);
  el.className = "include-pill " + (on ? "on" : "");
  el.textContent = on ? "✓ 已选" : "未选";
}

function renderDetail() {
  const pid = state.detailPid;
  const p = state.platforms.find((x) => x.id === pid);
  const r = state.detail.readiness[pid];
  const color = platformColor(p);
  const issues = r.issues.length
    ? `<div class="drawer-issues">${r.issues.map((i) =>
        `<div class="drawer-issue"><span class="mark-error">✗</span><span><strong>${esc(i.label)}</strong> · ${esc(i.note)}</span></div>`).join("")}</div>`
    : `<div class="drawer-ready">✓ 就绪</div>`;
  $("detail-content").innerHTML = `
    <div class="drawer-header" style="--brand:${color}">
      <div class="drawer-header-top">
        ${avatar(p, "avatar-lg")}
        <div class="min0">
          <div class="drawer-title">${esc(p.name)}<span class="drawer-group">${esc(p.group)}</span></div>
          <a class="drawer-url" href="${esc(p.upload_url)}" target="_blank" rel="noopener">${esc(p.upload_url.replace(/^https?:\/\//, ""))}</a>
          ${p.url_note ? `<div class="drawer-url-note">${esc(p.url_note)}</div>` : ""}
        </div>
      </div>
      <div class="drawer-header-meta">
        <button type="button" id="detail-include" class="include-pill"></button>
        ${r.ready ? '<span class="ready-badge ok">就绪</span>'
                  : `<span class="ready-badge bad">${r.issues.length} 项待处理</span>`}
        ${state.detail.overrides.includes(pid) ? '<span class="ready-badge custom">单独文案</span>' : '<span class="ready-badge pending">跟随文案</span>'}
        <span class="drawer-dirty hidden" id="detail-dirty">● 未保存</span>
      </div>
    </div>
    <div class="drawer-body">
      ${issues}
            ${groupedFieldsHtml(p)}
    </div>
    <div class="drawer-footer">
      <button class="btn ghost" id="detail-revert">还原</button>
      <span class="spacer"></span>
      <button class="btn primary" id="detail-save">保存</button>
    </div>`;
  renderDetailInclude();
  $("detail-revert").addEventListener("click", () => {
    delete state.drafts[pid];
    state.detailValues = null;
    initDetailValues(pid);
    renderDetail();
    renderPlatforms();
    toast("已还原");
  });
  $("detail-include").addEventListener("click", () => {
    state.included.has(pid) ? state.included.delete(pid) : state.included.add(pid);
    renderDetailInclude(); renderPlatforms();
  });
  $("detail-save").addEventListener("click", saveDetail);
  bindDetailFields(p);
  updateDetailDirty();
}

function updateDetailDirty() {
  const dirty = detailDirty();
  const row = document.querySelector(`.prow[data-pid="${state.detailPid}"] .draft-dot`);
  if (dirty && !row) renderPlatforms();
  if (!dirty && row) renderPlatforms();
  const badge = $("detail-dirty");
  if (badge) badge.classList.toggle("hidden", !dirty);
  const save = $("detail-save");
  if (save) save.disabled = !dirty;
}

function bindDetailFields(p) {
  $("detail-content").querySelectorAll("[data-field]").forEach((el) => {
    const key = el.dataset.field;
    const field = p.fields.find((f) => f.key === key);
    el.addEventListener("input", () => {
      state.detailValues[key] = el.type === "checkbox" ? el.checked : el.value;
      const counter = $("detail-content").querySelector(`[data-counter="${CSS.escape(key)}"]`);
      if (counter && field.limit) {
        const n = [...String(el.value)].length;
        counter.textContent = `${n} / ${field.limit}`;
        counter.classList.toggle("over", n > field.limit);
      }
      updateDetailDirty();
    });
    el.addEventListener("change", () => {
      state.detailValues[key] = el.type === "checkbox" ? el.checked : el.value;
      updateDetailDirty();
    });
  });
  $("detail-content").querySelectorAll("[data-chip-input]").forEach((input) => {
    const key = input.dataset.chipInput;
    const field = p.fields.find((f) => f.key === key);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === "," || e.key === "，") {
        e.preventDefault();
        const t = input.value.trim().replace(/^#/, "");
        if (!t) return;
        if (field.max_items && state.detailValues[key].length >= field.max_items) {
          return toastError(`${field.label}最多 ${field.max_items} 个`);
        }
        if (!state.detailValues[key].includes(t)) state.detailValues[key].push(t);
        renderDetail();
        const again = $("detail-content").querySelector(`[data-chip-input="${CSS.escape(key)}"]`);
        if (again) again.focus();
      } else if (e.key === "Backspace" && !input.value && state.detailValues[key].length) {
        state.detailValues[key].pop();
        renderDetail();
        const again = $("detail-content").querySelector(`[data-chip-input="${CSS.escape(key)}"]`);
        if (again) again.focus();
      }
    });
  });
  $("detail-content").querySelectorAll("[data-remove-chip]").forEach((btn) =>
    btn.addEventListener("click", () => {
      const key = btn.closest("[data-chips]").dataset.chips;
      state.detailValues[key] = state.detailValues[key].filter((t) => t !== btn.dataset.removeChip);
      renderDetail();
    }));
}

async function saveDetail() {
  const pid = state.detailPid;
  const p = state.platforms.find((x) => x.id === pid);
  const values = { ...state.detailValues };
  if (values.schedule) values.schedule = values.schedule.replace("T", " ") + ":00";
  else if ("schedule" in values) values.schedule = null;
  const data = await api("/api/platform-config",
    { episode_id: state.selectedId, platform: pid, values });
  if (!data.ok) return toastError(data.message);
  state.detail = data;
  state.detailInitial = JSON.stringify(state.detailValues);
  delete state.drafts[pid];
  toast("已保存", "success", 6000);
  renderDetail();
  renderPlatforms();
  renderAssets();
}


/* ------------------------------------------------------------ settings (appearance / fill defaults) */
(function initSettings() {
  const mq = window.matchMedia("(prefers-color-scheme: dark)");

  /* ---- Theme: follows the system by default; a manual choice is remembered ---- */
  const applyTheme = (mode) => {
    document.documentElement.dataset.theme = mode;
    $("theme-cards").querySelectorAll(".theme-card").forEach((c) =>
      c.classList.toggle("active", c.dataset.themeValue === mode));
  };
  const savedTheme = loadPref("theme", "system");
  applyTheme(["light", "dark", "system"].includes(savedTheme) ? savedTheme : "system");
  $("theme-cards").querySelectorAll(".theme-card").forEach((card) =>
    card.addEventListener("click", () => {
      const mode = card.dataset.themeValue;
      applyTheme(mode);
      savePref("theme", mode);
      toast(mode === "system"
        ? "跟随系统"
        : mode === "dark" ? "深色" : "浅色");
    }));
  /* System light/dark switch: in follow-system mode the CSS media query applies automatically */
  mq.addEventListener("change", () => {
    if (document.documentElement.dataset.theme === "system") applyTheme("system");
  });

  /* ---- Fill defaults: applied at startup; main-view changes are remembered too ---- */
  const setSegmented = (id, value) =>
    $(id).querySelectorAll("button").forEach((b) =>
      b.classList.toggle("active", b.dataset.value === value));
  const applyParallel = (v) => {
    state.parallel = v === "parallel";
    setSegmented("seg-parallel", v); setSegmented("set-parallel", v);
  };
  const applyDebug = (on) => {
    $("opt-debug").checked = on;
    $("set-debug").checked = on;
  };
  applyParallel(loadPref("parallel", "parallel") === "serial" ? "serial" : "parallel");
  applyDebug(loadPref("debug", "1") !== "0");
  $("set-parallel").querySelectorAll("button").forEach((b) =>
    b.addEventListener("click", () => { applyParallel(b.dataset.value); savePref("parallel", b.dataset.value); }));
  $("set-debug").addEventListener("change", (e) => {
    applyDebug(e.target.checked); savePref("debug", e.target.checked ? "1" : "0");
  });
  $("opt-debug").addEventListener("change", (e) => {
    $("set-debug").checked = e.target.checked;
    savePref("debug", e.target.checked ? "1" : "0");
  });

  /* ---- Glass opacity (macOS 27): controls --glass-a, persisted ---- */
  const glassSlider = $("set-glass");
  const applyGlass = (v) => {
    document.documentElement.style.setProperty("--glass-a", String(v / 100));
    if (glassSlider) glassSlider.value = String(v);
    const lab = $("glass-value");
    if (lab) lab.textContent = v <= 78 ? "更透明" : v >= 112 ? "更不透明" : "标准";
  };
  applyGlass(Math.min(130, Math.max(45, parseInt(loadPref("glass", "100"), 10) || 100)));
  if (glassSlider) glassSlider.addEventListener("input", (e) => {
    applyGlass(parseInt(e.target.value, 10));
    savePref("glass", e.target.value);
  });

  /* ---- Settings dialog open/close ---- */
  const open = () => {
    $("settings-modal").classList.remove("hidden");
    $("settings-backdrop").classList.remove("hidden");
    requestAnimationFrame(() => $("settings-modal").classList.add("open"));
  };
  const close = () => {
    $("settings-modal").classList.remove("open");
    $("settings-backdrop").classList.add("hidden");
    setTimeout(() => $("settings-modal").classList.add("hidden"), 200);
  };
  $("btn-settings").addEventListener("click", open);
  $("settings-close").addEventListener("click", close);
  $("settings-backdrop").addEventListener("click", close);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("settings-modal").classList.contains("hidden")) close();
  });
})();

refresh();

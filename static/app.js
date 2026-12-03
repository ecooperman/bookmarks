const API = "/api";
const PAGE_SIZE = 100;

// JSON in, JSON out; throws an Error carrying the server's message (shown with Global.showMessage).
async function api(url, method, body) {
  return Global.fetchJSON(url, {
    method: method || "GET",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

const listEl = document.getElementById("bookmark-list");
const countEl = document.getElementById("bookmark-count");
const moreBtn = document.getElementById("show-more");
const searchEl = document.getElementById("search");
const profileEl = document.getElementById("profile-filter");
const folderEl = document.getElementById("folder-filter");
const sortEl = document.getElementById("sort");

const state = { facets: { total: 0, profiles: [], folders: [] }, shown: 0, total: 0, loadId: 0 };
const number = (n) => n.toLocaleString();

// --- one bookmark --------------------------------------------------------------

function host(url) {
  try {
    return new URL(url).host.replace(/^www\./, "");
  } catch (e) {
    return url;
  }
}

function addedLabel(iso) {
  if (!iso) return null;
  const when = new Date(iso + (iso.endsWith("Z") ? "" : "Z"));
  return `Added ${when.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" })}`;
}

function buildBookmark(b) {
  const link = Global.el("a", { class: "bookmark-title", href: b.url, target: "_blank", rel: "noopener noreferrer" }, [b.title || b.url]);
  const meta = Global.el("div", { class: "bookmark-meta" }, [Global.el("span", { class: "bookmark-host" }, [host(b.url)])]);
  const added = addedLabel(b.added_at);
  if (added) meta.append(Global.el("span", {}, [added]));
  for (const place of b.places) {
    const where = place.folder ? `${place.profile} · ${place.folder}` : place.profile;
    meta.append(Global.el("span", { class: "bookmark-place", title: "Where it was bookmarked" }, [where]));
  }
  return Global.el("li", { class: "bookmark" }, [link, meta]);
}

// --- the list ------------------------------------------------------------------

function query(offset) {
  const params = new URLSearchParams({ sort: sortEl.value, limit: String(PAGE_SIZE), offset: String(offset) });
  if (searchEl.value.trim()) params.set("q", searchEl.value.trim());
  if (profileEl.value) params.set("profile", profileEl.value);
  if (profileEl.value && folderEl.value !== "") params.set("folder", folderEl.value === "(top)" ? "" : folderEl.value);
  return `${API}/bookmarks?${params}`;
}

function showCount() {
  if (!state.facets.total) countEl.textContent = "";
  else if (state.total === state.facets.total) countEl.textContent = `${number(state.total)} bookmarks`;
  else countEl.textContent = `${number(state.total)} of ${number(state.facets.total)}`;
}

function showEmpty() {
  listEl.replaceChildren();
  const note = state.facets.total
    ? "Nothing matches. Try fewer words, or another profile or folder."
    : "No bookmarks yet. Use Import bookmarks above with a file exported from your browser.";
  listEl.after(Global.el("p", { class: "empty-note", id: "empty-note" }, [note]));
}

async function loadBookmarks(more = false) {
  const id = ++state.loadId; // a newer search wins over a slower older one
  const offset = more ? state.shown : 0;
  const target = more ? moreBtn : listEl.parentElement;
  try {
    const page = await Global.withLoading(target, api(query(offset)));
    if (id !== state.loadId) return;
    document.getElementById("empty-note")?.remove();
    if (!more) listEl.replaceChildren();
    listEl.append(...page.items.map(buildBookmark));
    state.shown = offset + page.items.length;
    state.total = page.total;
    if (!page.total) showEmpty();
    moreBtn.classList.toggle("hidden", state.shown >= page.total);
    showCount();
  } catch (err) {
    Global.showMessage(err.message, "error");
  }
}

// --- the filters ---------------------------------------------------------------

function option(value, label) {
  return Global.el("option", { value }, [label]);
}

function fillProfiles() {
  const keep = profileEl.value;
  profileEl.replaceChildren(option("", "Every profile"), ...state.facets.profiles.map((p) => option(p.name, `${p.name} (${number(p.count)})`)));
  profileEl.value = state.facets.profiles.some((p) => p.name === keep) ? keep : "";
  fillFolders();
}

// A folder inside another is indented under it: "Work", then "   Docs".
function folderLabel(f) {
  const parts = f.folder.split(" / ");
  return `${"\u00a0\u00a0\u00a0".repeat(parts.length - 1)}${parts[parts.length - 1]} (${number(f.count)})`;
}

function fillFolders() {
  const keep = folderEl.value;
  const folders = state.facets.folders.filter((f) => f.profile === profileEl.value);
  folderEl.replaceChildren(
    option("", "Every folder"),
    ...folders.map((f) => (f.folder ? option(f.folder, folderLabel(f)) : option("(top)", `Not in a folder (${number(f.count)})`)))
  );
  folderEl.disabled = !profileEl.value;
  folderEl.value = [...folderEl.options].some((o) => o.value === keep) ? keep : "";
}

async function loadFacets() {
  state.facets = await api(`${API}/facets`);
  fillProfiles();
}

let searchTimer = null;
searchEl.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => loadBookmarks(), 250);
});
profileEl.addEventListener("change", () => {
  fillFolders();
  loadBookmarks();
});
folderEl.addEventListener("change", () => loadBookmarks());
sortEl.addEventListener("change", () => loadBookmarks());
moreBtn.addEventListener("click", () => loadBookmarks(true));

// --- importing a file ----------------------------------------------------------

const importToggle = document.getElementById("show-import");
const importForm = document.getElementById("import-form");
const profileInput = document.getElementById("import-profile");
const fileInput = document.getElementById("import-file");

function closeImport() {
  importForm.reset();
  importForm.classList.add("hidden");
  importToggle.classList.remove("hidden");
}

importToggle.addEventListener("click", () => {
  importForm.classList.remove("hidden");
  importToggle.classList.add("hidden");
  profileInput.focus();
});
document.getElementById("cancel-import").addEventListener("click", closeImport);
Global.suggest(profileInput, { items: () => state.facets.profiles.map((p) => ({ value: p.name, title: p.name })), avatar: false });

function importSummary(r) {
  const parts = [`${number(r.new_bookmarks)} new`];
  if (r.already_had) parts.push(`${number(r.already_had)} you already had`);
  if (r.skipped) parts.push(`${number(r.skipped)} skipped (browser pages and bookmarklets)`);
  return `Imported ${number(r.links_in_file)} links from ${r.profile}: ${parts.join(", ")}.`;
}

importForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const file = fileInput.files[0];
  if (!file) return;
  const submit = importForm.querySelector(".save-btn");
  submit.disabled = true;
  try {
    const html = await file.text();
    const result = await Global.withLoading(importForm, api(`${API}/import`, "POST", { profile: profileInput.value.trim(), html }));
    closeImport();
    Global.showMessage(importSummary(result), "success");
    await loadFacets();
    loadBookmarks();
  } catch (err) {
    Global.showMessage(err.message, "error");
  } finally {
    submit.disabled = false;
  }
});

// --- start -----------------------------------------------------------------------

Global.iconifyButtons(document);
Global.withLoading(listEl.parentElement, loadFacets())
  .catch((err) => Global.showMessage(err.message, "error"))
  .then(() => loadBookmarks());

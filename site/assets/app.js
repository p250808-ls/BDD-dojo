// 共用：側欄、複製按鈕、學習進度（存在瀏覽器的 localStorage，不會上傳）
const PAGES = [
  { href: "index.html", step: "★", title: "總覽與學習路線" },
  { href: "stage1.html", step: "1", title: "寫驗收條件", key: "stage1" },
  { href: "stage2.html", step: "2", title: "pytest 練 TDD", key: "stage2" },
  { href: "stage3.html", step: "3", title: "處理外部依賴（mock）", key: "stage3" },
  { href: "stage4.html", step: "4", title: "E2E 測試（Playwright）", key: "stage4" },
  { sep: "練習" },
  { href: "practice.html", step: "練", title: "練習素材：我的長照專案", key: "practice" },
  { href: "claude.html", step: "AI", title: "搭配 Claude Code 的練法", key: "claude" },
];
const STORE = "bdd-dojo:progress";

export function loadProgress() {
  try { return JSON.parse(localStorage.getItem(STORE)) || {}; } catch { return {}; }
}
function saveProgress(p) { localStorage.setItem(STORE, JSON.stringify(p)); }

function pageDone(p, key) {
  const items = Object.keys(p).filter((k) => k.startsWith(key + "."));
  const total = Number(p[key + ":total"] || 0);
  return total > 0 && items.filter((k) => p[k] === true).length >= total;
}

function renderSidebar() {
  const here = location.pathname.split("/").pop() || "index.html";
  const p = loadProgress();
  const side = document.querySelector(".sidebar");
  if (!side) return;
  const items = PAGES.map((pg) => {
    if (pg.sep) return `<li class="nav-sep">${pg.sep}</li>`;
    const cur = pg.href === here ? ' aria-current="page"' : "";
    const done = pg.key && pageDone(p, pg.key) ? ' class="done"' : "";
    return `<li${done}><a href="${pg.href}"${cur}><span class="step">${pg.step}</span>${pg.title}</a></li>`;
  }).join("");
  const keys = PAGES.filter((x) => x.key).map((x) => x.key);
  const doneCount = keys.filter((k) => pageDone(p, k)).length;
  side.innerHTML = `
    <button class="menu-toggle" type="button" aria-expanded="false">目錄</button>
    <a class="brand" href="index.html">BDD 道場</a>
    <p class="brand-sub">一個人開發的測試學習路線</p>
    <nav aria-label="章節"><ul class="nav">${items}</ul></nav>
    <div class="progress-total" data-testid="total-progress">已完成 ${doneCount} / ${keys.length} 章
      <div class="bar"><span style="width:${(doneCount / keys.length) * 100}%"></span></div></div>`;
  const btn = side.querySelector(".menu-toggle");
  btn.addEventListener("click", () => {
    const open = side.classList.toggle("open");
    btn.setAttribute("aria-expanded", String(open));
  });
}

function setupChecklists() {
  const p = loadProgress();
  document.querySelectorAll(".checklist[data-key]").forEach((list) => {
    const key = list.dataset.key;
    const boxes = [...list.querySelectorAll("input[type=checkbox]")];
    p[key + ":total"] = boxes.length;
    boxes.forEach((box, i) => {
      const id = `${key}.${i}`;
      box.checked = p[id] === true;
      box.addEventListener("change", () => {
        const now = loadProgress();
        now[id] = box.checked;
        now[key + ":total"] = boxes.length;
        saveProgress(now);
        renderSidebar();
      });
    });
  });
  saveProgress(p);
}

function setupCopy() {
  document.querySelectorAll(".code pre").forEach((pre) => {
    const btn = document.createElement("button");
    btn.className = "copy";
    btn.type = "button";
    btn.textContent = "複製";
    btn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(pre.innerText);
        btn.textContent = "已複製";
      } catch {
        btn.textContent = "請手動選取";
      }
      setTimeout(() => (btn.textContent = "複製"), 1500);
    });
    pre.parentElement.appendChild(btn);
  });
}

setupChecklists();
renderSidebar();
setupCopy();

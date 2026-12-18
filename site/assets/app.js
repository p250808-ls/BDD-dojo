// 共用：側欄、複製按鈕、學習進度（存在瀏覽器的 localStorage，不會上傳）
const PAGES = [
  { href: "intro.html", step: "▶", title: "作品簡介（簡報）" },
  { href: "index.html", step: "★", title: "總覽與測試方法地圖" },
  { href: "ux.html", step: "1", title: "設計使用體驗", key: "ux" },
  { href: "stage1.html", step: "2", title: "寫規格", key: "stage1" },
  { href: "stage2.html", step: "3", title: "讓規格自己檢查", key: "stage2" },
  { href: "stage3.html", step: "4", title: "防止改 A 壞 B", key: "stage3" },
  { href: "stage4.html", step: "5", title: "部署與上線後檢查", key: "stage4" },
  { href: "rules.html", step: "6", title: "把規則交給 AI", key: "rules" },
  { href: "review.html", step: "7", title: "讓 AI 審核 AI", key: "review" },
  { href: "security.html", step: "8", title: "資安守門員：電商七大商業邏輯攻擊", key: "security" },
  { href: "protect.html", step: "9", title: "用標籤保護既有測試", key: "protect" },
  { sep: "練習" },
  { href: "practice.html", step: "練", title: "練習素材：我的長照專案", key: "practice" },
  { href: "claude.html", step: "AI", title: "對 AI 說什麼", key: "claude" },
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
  // 「已完成 N / 9 章」只算有數字章號的章；練習素材、對 AI 說什麼可以勾，但不算章數
  const keys = PAGES.filter((x) => x.key && /^\d+$/.test(x.step)).map((x) => x.key);
  const doneCount = keys.filter((k) => pageDone(p, k)).length;
  // 勾檢查清單時側欄會重畫；目錄如果正開著，按鈕也要標示「打開」
  const open = side.classList.contains("open");
  side.innerHTML = `
    <button class="menu-toggle" type="button" aria-expanded="${open}">目錄</button>
    <a class="brand" href="index.html">AI 開發守門員</a>
    <p class="brand-sub">不寫程式，也能讓 AI 開發不出錯</p>
    <p class="brand-author">AI程式設計者 張司憲</p>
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
        setTimeout(() => (btn.textContent = "複製"), 1500);
      } catch {
        // 不能用剪貼簿（瀏覽器不允許）：先幫忙選好整段，讓人自己按複製
        window.getSelection().selectAllChildren(pre);
        btn.textContent = "已選好，請自己複製";
        setTimeout(() => (btn.textContent = "複製"), 5000);
      }
    });
    pre.parentElement.classList.add("has-copy");
    pre.parentElement.appendChild(btn);
  });
}

setupChecklists();
renderSidebar();
setupCopy();

// 會出現捲軸的程式碼區塊，要能用鍵盤捲動（無障礙檢查會抓這一點）
document.querySelectorAll("pre").forEach((pre) => {
  if (pre.scrollWidth > pre.clientWidth || pre.scrollHeight > pre.clientHeight) {
    pre.tabIndex = 0;
    pre.setAttribute("role", "region");
    pre.setAttribute("aria-label", pre.previousElementSibling?.textContent?.trim() || "程式碼");
  }
});

// ---------- Snowflakes ----------
function createSnow() {
  const snow = document.getElementById("snow");
  const count = 40;
  for (let i = 0; i < count; i++) {
    const f = document.createElement("div");
    f.className = "snowflake";
    f.innerHTML = ["❄","❅","❆","*","•"][Math.floor(Math.random()*5)];
    f.style.left = Math.random() * 100 + "vw";
    f.style.fontSize = (Math.random() * 16 + 8) + "px";
    f.style.animationDuration = (Math.random() * 10 + 8) + "s";
    f.style.animationDelay = (-Math.random() * 20) + "s";
    f.style.opacity = Math.random() * 0.5 + 0.3;
    f.style.filter = `blur(${Math.random() * 1.5}px)`;
    snow.appendChild(f);
  }
}
createSnow();

// ---------- Telegram WebApp init ----------
const tg = window.Telegram.WebApp;
tg.ready();
tg.expand();

const urlParams = new URLSearchParams(window.location.search);
let tgId = tg.initDataUnsafe?.user?.id || parseInt(urlParams.get("tg_id"));
let tgUser = tg.initDataUnsafe?.user || null;

if (!tgId) {
  document.getElementById("loader").innerHTML = "<p>⚠️ Откройте через Telegram</p>";
  throw new Error("no tg_id");
}

const API = ""; // относительные пути

async function api(path, method = "GET", body = null) {
  const opts = { method };
  if (body) {
    opts.headers = { "Content-Type": "application/json" };
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(API + path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw { status: res.status, ...data };
  return data;
}

function canSpinNow() {
  return new Date() >= SPIN_START_UTC;
}

// 🎄 Время старта рулетки (UTC). 27.12.2026 18:00 МСК = 15:00 UTC
const SPIN_START_UTC = new Date("2026-12-27T15:00:00Z");

function formatCountdown(ms) {
  if (ms <= 0) return "0 сек";
  const total = Math.floor(ms / 1000);
  const days = Math.floor(total / 86400);
  const hours = Math.floor((total % 86400) / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  const parts = [];
  if (days) parts.push(`${days} д`);
  if (hours) parts.push(`${hours} ч`);
  if (mins) parts.push(`${mins} мин`);
  parts.push(`${secs} сек`);
  return parts.join(" ");
}

// ---------- State ----------
let currentUser = null;

function show(id) {
  ["loader","profile","menu","roulette","result"].forEach(x => {
    document.getElementById(x).classList.toggle("hidden", x !== id);
  });
}

// ---------- Init ----------
async function init() {
  try {
    // регистрируем/обновляем профиль
    const payload = {
      tg_id: tgId,
      first_name: tgUser?.first_name || "",
      last_name: tgUser?.last_name || "",
      username: tgUser?.username || "",
    };
    const reg = await api("/api/register", "POST", payload);
    currentUser = reg.user;

    if (!currentUser.wishlist) {
      // Если вишлист пуст — открываем профиль
      document.getElementById("firstName").value = currentUser.first_name || "";
      document.getElementById("lastName").value = currentUser.last_name || "";
      show("profile");
    } else {
      showMenu();
    }
  } catch (e) {
    if (e.error === "blocked") {
      document.getElementById("loader").innerHTML = "<h2>⛔ Доступ закрыт</h2><p class='hint'>Вы заблокированы администратором.</p>";
    } else {
      console.error(e);
      document.getElementById("loader").innerHTML = "<p>Ошибка загрузки</p>";
    }
  }
}

function showMenu() {
  show("menu");
  const name = `${currentUser.first_name || ""} ${currentUser.last_name || ""}`.trim();
  document.getElementById("userBadge").innerHTML = `Вы: <b>${name || "Участник"}</b>`;

  const spinBtn = document.getElementById("spinBtn");
  const hint = document.getElementById("menuHint");

  if (currentUser.assigned_to) {
    spinBtn.disabled = true;
    spinBtn.textContent = "🎁 Рулетка уже крутилась";
    hint.textContent = "Ты уже знаешь, кому даришь подарок 🎉";
    return;
  }

  if (!canSpinNow()) {
    spinBtn.disabled = true;
    spinBtn.textContent = "⏳ Рулетка ещё закрыта";
    startCountdown();
  } else {
    spinBtn.disabled = false;
    spinBtn.textContent = "🎰 Крутить рулетку";
    hint.textContent = "Крути рулетку, чтобы узнать, кому даришь подарок";
  }
}

let countdownInterval = null;

function startCountdown() {
  const hint = document.getElementById("menuHint");
  if (countdownInterval) clearInterval(countdownInterval);

  function tick() {
    const now = new Date();
    const diff = SPIN_START_UTC - now;
    if (diff <= 0) {
      clearInterval(countdownInterval);
      countdownInterval = null;
      // Время пришло — перерисуем меню
      if (currentUser && !currentUser.assigned_to) {
        showMenu();
      }
      return;
    }
    hint.innerHTML = `⏳ Рулетка откроется <b>27.12.2026 в 18:00 (МСК)</b><br>Осталось: <b>${formatCountdown(diff)}</b>`;
  }

  tick();
  countdownInterval = setInterval(tick, 1000);
}

// ---------- Save profile ----------
document.getElementById("saveProfileBtn").addEventListener("click", async () => {
  const firstName = document.getElementById("firstName").value.trim();
  const lastName = document.getElementById("lastName").value.trim();
  const wishlist = document.getElementById("wishlist").value.trim();

  if (!firstName || !lastName) {
    alert("Пожалуйста, укажите имя и фамилию");
    return;
  }
  if (!wishlist) {
    alert("Опишите, что вы хотите получить в подарок");
    return;
  }

  try {
    await api("/api/profile", "POST", {
      tg_id: tgId,
      first_name: firstName,
      last_name: lastName,
      username: tgUser?.username || "",
      photo_url: currentUser.photo_url || ""
    });
    await api("/api/wishlist", "POST", { tg_id: tgId, wishlist });
    currentUser.first_name = firstName;
    currentUser.last_name = lastName;
    currentUser.wishlist = wishlist;
    showMenu();
  } catch (e) {
    alert(e.message || "Ошибка сохранения");
  }
});

// ---------- Roulette ----------
document.getElementById("spinBtn").addEventListener("click", async () => {
  if (!canSpinNow()) {
    alert("Рулетка откроется 27.12.2026 в 18:00 (МСК).");
    return;
  }
  try {
    const res = await api(`/api/candidates/${tgId}`);
    const cands = res.candidates || [];
    if (cands.length === 0) {
      alert("Пока нет доступных участников. Подожди, когда другие заполнят вишлист.");
      return;
    }
    startRoulette(cands);
  } catch (e) {
    if (e.error === "already_assigned") {
      alert("Ты уже крутил рулетку!");
      location.reload();
    } else if (e.error === "not_started") {
      alert("Рулетка откроется 27.12.2026 в 18:00 (МСК).");
      startCountdown();
    } else {
      alert(e.message || "Ошибка");
    }
  }
});

let rouletteCandidates = [];
let rouletteSpinning = false;

function startRoulette(cands) {
  rouletteCandidates = cands;
  show("roulette");

  const track = document.getElementById("track");
  track.innerHTML = "";
  track.style.transform = "translateX(0)";

  // Создаём много повторений для эффекта
  const repeats = 6;
  for (let r = 0; r < repeats; r++) {
    cands.forEach(c => {
      const item = document.createElement("div");
      item.className = "roulette-item";
      const name = `${c.first_name || ""} ${c.last_name || ""}`.trim() || "Участник";
      item.innerHTML = `
        ${c.photo_url ? `<img src="${c.photo_url}" alt="" onerror="this.style.display='none'"/>` : `<img alt=""/>`}
        <div>${name}</div>
      `;
      track.appendChild(item);
    });
  }

  document.getElementById("startRouletteBtn").disabled = false;
  document.getElementById("startRouletteBtn").onclick = () => spinNow();
}

function spinNow() {
  if (rouletteSpinning) return;
  rouletteSpinning = true;
  document.getElementById("startRouletteBtn").disabled = true;

  const track = document.getElementById("track");
  const itemWidth = 136; // 120 + margin 16

  // Выбираем случайного победителя
  const winnerIdx = Math.floor(Math.random() * rouletteCandidates.length);
  const winner = rouletteCandidates[winnerIdx];

  // Позиция в track: сколько элементов до победителя в последнем повторе
  const totalItems = rouletteCandidates.length * 6;
  const targetItemIndex = (6 - 1) * rouletteCandidates.length + winnerIdx;
  const wrapWidth = document.querySelector(".roulette-wrap").offsetWidth;
  const centerOffset = wrapWidth / 2 - itemWidth / 2;

  // Небольшой рандом, чтобы не всегда ровно в центр
  const jitter = (Math.random() - 0.5) * 40;
  const translateX = -(targetItemIndex * itemWidth) + centerOffset + jitter;

  track.style.transition = "transform 3.5s cubic-bezier(0.15, 0.9, 0.3, 1)";
  track.style.transform = `translateX(${translateX}px)`;

  setTimeout(async () => {
    try {
      const res = await api("/api/spin", "POST", { tg_id: tgId, target_id: winner.tg_id });
      showResult(res.target);
      currentUser.assigned_to = res.target.tg_id;
    } catch (e) {
      alert(e.message || "Ошибка при назначении");
      location.reload();
    } finally {
      rouletteSpinning = false;
    }
  }, 3600);
}

function showResult(target) {
  show("result");
  document.getElementById("resPhoto").src = target.photo_url || "";
  const name = `${target.first_name || ""} ${target.last_name || ""}`.trim() || "Участник";
  document.getElementById("resName").textContent = name;
  document.getElementById("resWish").textContent = target.wishlist || "—";
}

document.getElementById("rulesOkBtn").addEventListener("click", () => {
  location.reload();
});

// ---------- Wishlist modals ----------
document.getElementById("myWishBtn").addEventListener("click", () => {
  openWishModal("📝 Мой вишлист", currentUser.wishlist || "", true);
});

document.getElementById("targetWishBtn").addEventListener("click", async () => {
  if (!currentUser.assigned_to) {
    alert("Ты ещё не крутил рулетку");
    return;
  }
  try {
    const res = await api(`/api/user/${currentUser.assigned_to}`);
    openWishModal(`🎁 ${res.user.first_name} ${res.user.last_name}`, res.user.wishlist || "", false);
  } catch (e) {
    alert("Не удалось загрузить");
  }
});

let modalEditable = false;
function openWishModal(title, text, editable) {
  document.getElementById("wishModalTitle").textContent = title;
  document.getElementById("wishModalText").value = text;
  document.getElementById("wishModalText").readOnly = !editable;
  document.getElementById("wishSaveBtn").style.display = editable ? "" : "none";
  modalEditable = editable;
  document.getElementById("wishModal").classList.remove("hidden");
}

document.getElementById("wishCancelBtn").addEventListener("click", () => {
  document.getElementById("wishModal").classList.add("hidden");
});

document.getElementById("wishSaveBtn").addEventListener("click", async () => {
  const newText = document.getElementById("wishModalText").value.trim();
  if (!newText) return;
  try {
    await api("/api/wishlist", "POST", { tg_id: tgId, wishlist: newText });
    currentUser.wishlist = newText;
    document.getElementById("wishModal").classList.add("hidden");
    alert("Сохранено ✅");
  } catch (e) {
    alert(e.message || "Нельзя изменить вишлист: рулетка уже крутилась");
  }
});

// Старт
init();
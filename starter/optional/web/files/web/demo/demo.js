// 示範畫面：只負責顯示。真正的專案裡，檢查和存檔由規則程式負責。
const customer = document.querySelector("#customer");
const message = document.querySelector("#message");

document.querySelector("#order").addEventListener("submit", (event) => {
  event.preventDefault();
  const name = customer.value.trim();
  message.textContent = name ? `已建立${name}的訂單` : "請輸入客戶名稱";
});

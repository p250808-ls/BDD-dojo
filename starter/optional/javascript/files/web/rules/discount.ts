// 會員折扣（示範）。規則只算結果，不碰畫面；畫面只負責呼叫它、顯示結果。
export type Member = "一般" | "金卡";

export function price(total: number, member: Member): number {
  if (member === "金卡" && total >= 1000) {
    return total - 100;
  }
  return total;
}

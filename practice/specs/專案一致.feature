# language: zh-TW
# 同一件事寫在好幾個地方時，很容易改了一處、忘了另一處。
# 這裡的場景讓電腦每次都幫你對一次。
# 規則：只有人可以改這個檔案。AI 想改，要先說明原因、經過你同意。

功能: 專案裡寫在好幾處的東西要保持一致
  給 AI 的規則、起手包的副本，跟實際的專案要對得起來。

  場景: CLAUDE.md 提到的檔案都真的存在
    當 讀出「CLAUDE.md」提到的檔案
    那麼 每個檔案都真的存在

  場景大綱: 起手包的副本和主程式一模一樣
    那麼 「<副本>」和「<主程式>」的內容一模一樣

    例子:
      | 副本                                    | 主程式                   |
      | starter/project/tools/report.py         | practice/tools/report.py |
      | starter/project/.claude/hooks/guard.py  | .claude/hooks/guard.py   |

  場景: 簡報裡的範例報表，場景數跟規格裡實際的場景數一樣
    當 數出「practice/specs」和「practice/solutions」裡一共有幾個場景
    那麼 簡報範例報表寫的場景數跟它一樣

  場景: 中文報表和守門員，對「哪些是規格、哪些是自動關卡」的判斷一模一樣
    當 拿專案裡的每一個檔案，分別問守門員和中文報表
    那麼 兩邊判斷是規格的檔案一樣，判斷是自動關卡的檔案也一樣

  場景大綱: CI 把這次改到的所有檔案交給報表，不先自己篩選
    那麼 「<CI 設定>」把這次改到的所有檔案交給報表，沒有先只挑 .feature 或用自己的規則篩選

    例子:
      | CI 設定                                   |
      | .github/workflows/ci.yml                  |
      | starter/project/.github/workflows/ci.yml  |


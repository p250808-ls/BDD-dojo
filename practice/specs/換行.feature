# language: zh-TW
# 規則：只有人可以改這個檔案。AI 想改，要先說明原因、經過你同意。

功能: 換行一致
  在 Windows 和 Linux 取出專案，換行都要一樣，不然同一個檔案會被當成整份都改過。

  場景大綱: 專案有 .gitattributes，預設換行是 LF
    那麼 「<專案>」有 .gitattributes，而且預設換行是 LF

    例子:
      | 專案            |
      | .               |
      | starter/project |

  場景: 少了 .gitattributes 時亮紅燈
    假設 專案裡沒有 .gitattributes
    當 執行換行檢查
    那麼 檢查沒通過，原因寫「缺少 .gitattributes」

  場景: 一般文字檔出現 CRLF 時亮紅燈
    假設 專案裡的「app/規則.py」用 CRLF 換行
    當 執行換行檢查
    那麼 檢查沒通過，原因寫「app/規則.py 用了 CRLF」

  場景: Windows 批次檔用 CRLF 是允許的
    假設 專案裡的「run.bat」用 CRLF 換行
    當 執行換行檢查
    那麼 檢查通過

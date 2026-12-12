-- 図・表・式を「図4.1」「表4.1」「式(4.1)」と番号で参照するための pandoc フィルタ。
--
-- 書き方（docs/thesis/style.md）:
--   図   ![キャプション](docs/thesis/figures/x.png){#fig:名前}
--   表   ::: {#tbl:名前}  （表とキャプション）  :::
--   式   $$ ... $$ `<eq:名前>`{=typst}
--   参照 @fig:名前 ・ @tbl:名前 ・ @eq:名前
--
-- (1) pandoc の Markdown は表のキャプションに {#tbl:...} を書けない。囲みに付けた
--     id のままだと Typst では囲みの block にラベルが付いて参照できないので，
--     囲みを外して id を表そのものに移す。
-- (2) @fig:名前 などは pandoc では文献の引用として読まれ，Typst で
--     「文献に無いキー」として落ちる。接頭辞 fig/tbl/eq/sec の引用は
--     Typst の参照 @名前 にそのまま書き換える。

function Div(div)
  if div.identifier:match("^tbl:") and #div.content == 1 and div.content[1].t == "Table" then
    local tbl = div.content[1]
    tbl.identifier = div.identifier
    return tbl
  end
end

local function is_ref(id)
  return id:match("^fig:") or id:match("^tbl:") or id:match("^eq:") or id:match("^sec:")
end

function Cite(cite)
  local out = {}
  for _, c in ipairs(cite.citations) do
    if not is_ref(c.id) then return nil end
    table.insert(out, pandoc.RawInline("typst", "@" .. c.id))
  end
  return out
end

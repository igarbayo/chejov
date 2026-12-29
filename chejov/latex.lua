-- Keeps only what is read: drops the code, and turns citations, links, images and tables into simple LaTeX.
local function tex(blocks) return (pandoc.write(pandoc.Pandoc(blocks), "latex"):gsub("%s*\n%s*", " ")) end
local function removed(what) io.stderr:write("REMOVED " .. what .. "\n") end
local function plain(s) return (s:gsub("[^%w%-_:.]", "-")) end

local count = 0
local function make_table(t)
  count = count + 1
  local s = pandoc.utils.to_simple_table(t)
  local rows = {}
  local function row(cs)
    local r = {}
    for _, c in ipairs(cs) do r[#r + 1] = tex(c) end
    if #r > 0 then rows[#rows + 1] = table.concat(r, " & ") end
  end
  row(s.headers)
  for _, f in ipairs(s.rows) do row(f) end
  local caption_tex = pandoc.utils.stringify(s.caption) ~= "" and "\\caption{" .. tex({pandoc.Plain(s.caption)}) .. "}" or ""
  return pandoc.RawBlock("latex", "\\begin{table}\\begin{tabular}{l}" .. table.concat(rows, " \\\\ ") .. "\\end{tabular}" .. caption_tex .. "\\end{table}")
end

local function make_figure(f)
  local caption_tex = f.caption and f.caption.long and #f.caption.long > 0 and "\\caption{" .. tex(f.caption.long) .. "}" or ""
  return pandoc.RawBlock("latex", "\\begin{figure}" .. caption_tex .. "\\end{figure}")
end

return {
  {
    CodeBlock = function() removed("code block"); return {} end,
    Code = function(c) return pandoc.Str(c.text) end,
    RawBlock = function(b) if b.format ~= "latex" and b.format ~= "tex" then removed("part in " .. b.format); return {} end end,
    RawInline = function(b) if b.format ~= "latex" and b.format ~= "tex" then return {} end end,
    Cite = function(c)
      local k = {}
      for _, x in ipairs(c.citations) do k[#k + 1] = plain(x.id) end
      return pandoc.RawInline("latex", "\\cite{" .. table.concat(k, ",") .. "}")
    end,
    Link = function(l)
      if l.target:match("^%a+://") then  -- a link to another page is a source
        local r = pandoc.List(l.content)
        r:insert(pandoc.RawInline("latex", "\\cite{" .. plain(l.target) .. "}"))
        return r
      end
      return l.content
    end,
    Span = function(s) return s.content end,
    Div = function(d) return d.content end,
    Header = function(h) h.identifier = ""; h.level = h.level + 0; return h end,
  },
  { Image = function(i) return #i.caption > 0 and i.caption or {} end, Table = make_table, Figure = make_figure },
}

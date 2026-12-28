-- Deja solo lo que se lee: quita el código, y convierte citas, enlaces, imágenes y tablas en LaTeX sencillo.
local function tex(bloques) return (pandoc.write(pandoc.Pandoc(bloques), "latex"):gsub("%s*\n%s*", " ")) end
local function quitado(que) io.stderr:write("QUITADO " .. que .. "\n") end
local function llano(s) return (s:gsub("[^%w%-_:.]", "-")) end

local tabla = 0
local function hacer_tabla(t)
  tabla = tabla + 1
  local s = pandoc.utils.to_simple_table(t)
  local filas = {}
  local function fila(cs)
    local r = {}
    for _, c in ipairs(cs) do r[#r + 1] = tex(c) end
    if #r > 0 then filas[#filas + 1] = table.concat(r, " & ") end
  end
  fila(s.headers)
  for _, f in ipairs(s.rows) do fila(f) end
  local pie = pandoc.utils.stringify(s.caption) ~= "" and "\\caption{" .. tex({pandoc.Plain(s.caption)}) .. "}" or ""
  return pandoc.RawBlock("latex", "\\begin{table}\\begin{tabular}{l}" .. table.concat(filas, " \\\\ ") .. "\\end{tabular}" .. pie .. "\\end{table}")
end

local function figura(f)
  local pie = f.caption and f.caption.long and #f.caption.long > 0 and "\\caption{" .. tex(f.caption.long) .. "}" or ""
  return pandoc.RawBlock("latex", "\\begin{figure}" .. pie .. "\\end{figure}")
end

return {
  {
    CodeBlock = function() quitado("bloque de código"); return {} end,
    Code = function(c) return pandoc.Str(c.text) end,
    RawBlock = function(b) if b.format ~= "latex" and b.format ~= "tex" then quitado("trozo en " .. b.format); return {} end end,
    RawInline = function(b) if b.format ~= "latex" and b.format ~= "tex" then return {} end end,
    Cite = function(c)
      local k = {}
      for _, x in ipairs(c.citations) do k[#k + 1] = llano(x.id) end
      return pandoc.RawInline("latex", "\\cite{" .. table.concat(k, ",") .. "}")
    end,
    Link = function(l)
      if l.target:match("^%a+://") then  -- un enlace a otra página es una fuente
        local r = pandoc.List(l.content)
        r:insert(pandoc.RawInline("latex", "\\cite{" .. llano(l.target) .. "}"))
        return r
      end
      return l.content
    end,
    Span = function(s) return s.content end,
    Div = function(d) return d.content end,
    Header = function(h) h.identifier = ""; h.level = h.level + 0; return h end,
  },
  { Image = function(i) return #i.caption > 0 and i.caption or {} end, Table = hacer_tabla, Figure = figura },
}

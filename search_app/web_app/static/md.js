(function (root) {
  'use strict';

  function esc(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function inline(src) {
    var codes = [];
    var s = String(src).replace(/\u0000/g, '').replace(/`([^`]+)`/g, function (m, c) {
      codes.push(c);
      return '\u0000' + (codes.length - 1) + '\u0000';
    });
    s = esc(s);
    s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, function (m, t, u) {
      return '<a href="' + u + '" target="_blank" rel="noopener noreferrer">' + t + '</a>';
    });
    s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?!\w)/g, '$1<em>$2</em>');
    s = s.replace(/\u0000(\d+)\u0000/g, function (m, i) { return '<code>' + esc(codes[+i]) + '</code>'; });
    return s;
  }

  function cells(line) {
    return line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(function (c) { return c.trim(); });
  }

  function md(src) {
    var lines = String(src).replace(/\r\n?/g, '\n').split('\n');
    var out = [], i = 0, para = [], list = null, m;

    function flushPara() { if (para.length) { out.push('<p>' + inline(para.join(' ')) + '</p>'); para = []; } }
    function flushList() {
      if (list) {
        out.push('<' + list.t + '>' + list.items.map(function (x) { return '<li>' + inline(x) + '</li>'; }).join('') + '</' + list.t + '>');
        list = null;
      }
    }

    if (lines[0] && lines[0].trim() === '---') {
      var j = 1;
      while (j < lines.length && lines[j].trim() !== '---') j++;
      if (j < lines.length) { out.push('<pre class="fm">' + esc(lines.slice(1, j).join('\n')) + '</pre>'); i = j + 1; }
    }

    for (; i < lines.length; i++) {
      var ln = lines[i];
      if (/^\s*```/.test(ln)) {
        flushPara(); flushList();
        var buf = []; i++;
        while (i < lines.length && !/^\s*```/.test(lines[i])) { buf.push(lines[i]); i++; }
        out.push('<pre><code>' + esc(buf.join('\n')) + '</code></pre>');
        continue;
      }
      if (/^\s*$/.test(ln)) { flushPara(); flushList(); continue; }
      if ((m = ln.match(/^(#{1,6})\s+(.*?)\s*#*\s*$/))) {
        flushPara(); flushList();
        out.push('<h' + m[1].length + '>' + inline(m[2]) + '</h' + m[1].length + '>');
        continue;
      }
      if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(ln)) { flushPara(); flushList(); out.push('<hr>'); continue; }
      if ((m = ln.match(/^\s*>\s?(.*)$/))) { flushPara(); flushList(); out.push('<blockquote>' + inline(m[1]) + '</blockquote>'); continue; }
      if (/^\s*\|.*\|\s*$/.test(ln) && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(lines[i + 1])) {
        flushPara(); flushList();
        var head = cells(ln), rows = [];
        i += 2;
        while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) { rows.push(cells(lines[i])); i++; }
        i--;
        out.push('<table><thead><tr>' + head.map(function (c) { return '<th>' + inline(c) + '</th>'; }).join('') + '</tr></thead><tbody>' +
          rows.map(function (r) { return '<tr>' + r.map(function (c) { return '<td>' + inline(c) + '</td>'; }).join('') + '</tr>'; }).join('') +
          '</tbody></table>');
        continue;
      }
      if ((m = ln.match(/^\s*[-*+]\s+(.*)$/))) {
        flushPara();
        if (!list || list.t !== 'ul') { flushList(); list = { t: 'ul', items: [] }; }
        list.items.push(m[1]); continue;
      }
      if ((m = ln.match(/^\s*\d+[.)]\s+(.*)$/))) {
        flushPara();
        if (!list || list.t !== 'ol') { flushList(); list = { t: 'ol', items: [] }; }
        list.items.push(m[1]); continue;
      }
      flushList();
      para.push(ln.trim());
    }
    flushPara(); flushList();
    return out.join('\n');
  }

  root.GitSkillsMd = { md: md, esc: esc, inline: inline };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.GitSkillsMd;
})(typeof window !== 'undefined' ? window : globalThis);

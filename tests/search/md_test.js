const assert = require('assert');
const { md } = require('../../search_app/web_app/static/md.js');

const ALLOWED = [
  /^<\/?(p|h[1-6]|ul|ol|li|pre|code|strong|em|table|thead|tbody|tr|th|td|blockquote)>$/,
  /^<pre class="fm">$/, /^<hr>$/, /^<\/a>$/,
  /^<a href="https?:\/\/[^"<>\s]*" target="_blank" rel="noopener noreferrer">$/,
];
function assertOnlySafeTags(html, label) {
  for (const tag of html.match(/<[^>]*>/g) || []) {
    assert(ALLOWED.some(re => re.test(tag)), `${label}: unexpected tag ${tag} in ${html}`);
  }
}

for (const evil of [
  '<script>alert(1)</script>', '<img src=x onerror=alert(1)>', '<iframe src=//evil></iframe>',
  '# <b onmouseover=1>x</b>', '- <svg onload=alert(1)>', '> <a href="javascript:alert(1)">x</a>',
  '| <img src=x onerror=1> | b |\n|---|---|\n| <script>1</script> | c |',
  '```\n<script>alert(1)</script>\n```', '`<script>alert(1)</script>`',
  '---\nname: <script>alert(1)</script>\n---\nbody', '**<script>1</script>**',
]) {
  assertOnlySafeTags(md(evil), evil);
}
assert(!md('[x](javascript:alert(1))').includes('href='), 'javascript: links must not become links');
assert(md('[ok](https://example.com/a?b=1&c=2)').includes('href="https://example.com/a?b=1&amp;c=2"'));
assertOnlySafeTags(md('[x](https://a.com/"onmouseover="1)'), 'quote in url');
assertOnlySafeTags(md('[x](https://a.com/?a=1&b=<img src=x>)'), 'tag in url');

assert.strictEqual(md('# Title'), '<h1>Title</h1>');
assert(md('Some **bold** and *italic* and `code`').includes('<strong>bold</strong>'));
assert(md('- a\n- b').includes('<ul><li>a</li><li>b</li></ul>'));
assert(md('1. a\n2. b').includes('<ol><li>a</li><li>b</li></ol>'));
assert(md('```js\nlet a = 1 < 2;\n```').includes('let a = 1 &lt; 2;'));
assert(md('---\nname: x\n---\n# H').startsWith('<pre class="fm">name: x</pre>'));
assert(md('| a | b |\n|---|---|\n| 1 | 2 |').includes('<th>a</th>'));
assert(md('line one\nline two').includes('<p>line one line two</p>'));
assert.strictEqual(md(''), '');
assert.doesNotThrow(() => md('\u0000`\u00001`' + '`'.repeat(5) + '\n```\nunclosed'));
console.log('md.js: all checks passed');

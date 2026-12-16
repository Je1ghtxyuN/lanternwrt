import { build } from 'vite'
import { readFile, mkdir, writeFile } from 'node:fs/promises'

// One file can be previewed without a server, router or network connection.
const result = await build({
  logLevel: 'error',
  build: {
    write: false,
    assetsInlineLimit: 100000,
    cssCodeSplit: false,
    rolldownOptions: { output: { codeSplitting: false } },
  },
})
const outputs = (Array.isArray(result) ? result : [result]).flatMap((r) => r.output)
const js = outputs.filter((it) => it.type === 'chunk')
const css = outputs.find((it) => it.fileName.endsWith('.css'))
if (js.length !== 1 || !css) throw new Error('Expected one script and one style sheet')
const logo = (await readFile('public/lantern.svg')).toString('base64')
const template = await readFile('index.html', 'utf8')
const notice =
  (await readFile('../LICENSE', 'utf8')) + '\n' + (await readFile('../THIRD_PARTY_NOTICES.txt', 'utf8'))
const page = template
  .replace(
    '</body>',
    () =>
      '<template id="licenses">' +
      notice.replaceAll('&', '&amp;').replaceAll('<', '&lt;') +
      '</template></body>',
  )
  .replace('./lantern.svg', 'data:image/svg+xml;base64,' + logo)
  .replace('</head>', '<style>' + css.source + '</style></head>')
  .replace(
    /<script [^>]+><\/script>/,
    () => '<script type="module">' + js[0].code.replace(/<\/script/gi, '<\\/script') + '</script>',
  )
await mkdir('../build', { recursive: true })
await writeFile('../build/lanternwrt-demo.html', page)
console.log('Standalone HTML:', Buffer.byteLength(page), 'bytes')

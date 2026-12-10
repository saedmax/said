// Inline all CSS/JS into one offline HTML file: dist/pit-map-offline.html
const fs = require('fs');
const path = require('path');
const dir = __dirname;
const read = f => fs.readFileSync(path.join(dir, f), 'utf8');
let html = read('index.html');
html = html.replace(/<link rel="stylesheet" href="([^"]+)">/g, (_, f) => '<style>\n' + read(f) + '\n</style>');
html = html.replace(/<script src="([^"]+)"><\/script>/g, (_, f) =>
  '<script>\n' + read(f).replace(/<\/script/gi, '<\\/script') + '\n</script>');
fs.mkdirSync(path.join(dir, 'dist'), { recursive: true });
fs.writeFileSync(path.join(dir, 'dist', 'pit-map-offline.html'), html);
console.log('built dist/pit-map-offline.html', Math.round(html.length / 1024), 'KB');

// A loopback preview of the Pages artifact at the repository subpath.
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {extname} from 'node:path';

const base = '/ring-station/';
const files = /^(?:index\.html|LICENSE(?:-MODULES)?|NOTICE|src\/(?:[\w-]+\.(?:js|css|html)|assets\/[\w.-]+)|vendor\/three\/(?:three\.(?:core|module)\.js|addons\/controls\/OrbitControls\.js)|modules\/(?:index|m\d{3})\.json|thumbs\/(?:slot-)?m\d{3}\.svg|thumbs\/render\/m\d{3}\.webp|shots\/[\w-]+\.(?:jpg|webm))$/;
const types = {'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json',
  '.webp':'image/webp','.svg':'image/svg+xml','.jpg':'image/jpeg','.webm':'video/webm'};

export async function preview() {
  const server = createServer(async (req,res) => {
    const path = new URL(req.url,'http://localhost').pathname;
    const file = path.slice(base.length) || 'index.html';
    if (req.method !== 'GET' || !path.startsWith(base) || !files.test(file)) {
      res.writeHead(404).end(); return;
    }
    try {
      const bytes = await readFile(new URL('../'+file,import.meta.url));
      res.writeHead(200,{'Content-Type':types[extname(file)] ?? 'text/plain'}).end(bytes);
    } catch {res.writeHead(404).end();}
  });
  await new Promise((resolve,reject) => server.once('error',reject).listen(0,'127.0.0.1',resolve));
  return {url:'http://127.0.0.1:'+server.address().port+base,
    close:() => new Promise(resolve => {server.close(resolve); server.closeAllConnections();})};
}
if (import.meta.main) console.log((await preview()).url);

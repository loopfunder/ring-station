// Optional development tool. Requires an existing Playwright and ffmpeg.
import {mkdtemp,mkdir,rename,rm,writeFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {spawnSync} from 'node:child_process';
import {parseArgs} from 'node:util';
import {preview} from './preview-pages.mjs';

const {values} = parseArgs({options:{
  playwright:{type:'string',default:'playwright'}, browser:{type:'string'}, out:{type:'string',default:'shots'},
  published:{type:'boolean'}, help:{type:'boolean'}, single:{type:'boolean'}, scale:{type:'string',default:'2'}
}});
if (values.help) {
  console.log('node tools/make-replay.mjs [--playwright module] [--browser executable] [--single] [--published] [--scale pixel ratio, default 2] [--out directory]');
  process.exit(0);
}
const {chromium} = await import(values.playwright);
const out = resolve(values.out);
await mkdir(out,{recursive:true});
const stage = await mkdtemp(join(out,'.capture-'));
let browser,site;
try {
  site = await preview();
  browser = await chromium.launch({headless:true,executablePath:values.browser,
    args:[...(values.single ? ['--single-process','--in-process-gpu','--disable-gpu'] : []),'--use-gl=angle','--use-angle=swiftshader-webgl','--enable-unsafe-swiftshader']});
  // Pixel ratio 2 keeps the shaded module hulls legible on the whole-ring view.
  const page = await browser.newPage({viewport:{width:1280,height:900},deviceScaleFactor:Number(values.scale)||1,reducedMotion:'reduce'});
  // Captures are spectators. Only the public history and local artifact are needed.
  await page.route('**/*',async route => {
    const url = new URL(route.request().url());
    if (values.published && url.origin === new URL(site.url).origin &&
        /^\/ring-station\/(?:modules\/(?:index|m\d{3})\.json|thumbs\/(?:slot-)?m\d{3}\.svg)$/.test(url.pathname)) {
      const response = await fetch('https://loopfunder.github.io'+url.pathname,{signal:AbortSignal.timeout(10000)});
      return route.fulfill({status:response.status,contentType:response.headers.get('content-type'),body:Buffer.from(await response.arrayBuffer())});
    }
    if (url.origin === new URL(site.url).origin ||
        (url.origin === 'https://loopfunder.com' && url.pathname === '/api/desk' &&
        url.searchParams.get('action') === 'timeline' && route.request().method() === 'GET')) return route.continue();
    return route.abort();
  });
  await page.goto(site.url+'?replay=1#atlas');
  await page.locator('#progress[data-ready=true]').waitFor();
  await page.locator('#replay-panel[data-ready=true]').waitFor();
  await page.locator('#view-mode').filter({hasText:/3D view|Berth map/}).waitFor();
  const range = page.locator('#scrubber'), atlas = page.locator('.observation');
  const length = Number(await range.getAttribute('max'));
  const duration = Math.min(40,length*.25), intervals = Math.min(length,Math.ceil(duration*24));
  const manifest = [];
  for (let i=0;i<=intervals;i++) {
    const step = intervals ? Math.round(length*i/intervals) : 0;
    // The ring builds one shaded hull per frame after each step, so wait until every installed module has one.
    await range.evaluate(async (el,[n,frames]) => {
      el.value=String(n); el.dispatchEvent(new Event('input'));
      for (let f=0;f<frames;f++) await new Promise(done => requestAnimationFrame(done));
    },[step,length+3]);
    const name = 'frame-'+i+'.jpg';
    await atlas.screenshot({path:join(stage,name),type:'jpeg',quality:94});
    manifest.push("file '"+name+"'",'duration '+(i===intervals ? 1.5 : duration/intervals));
    if (i===intervals) manifest.push("file '"+name+"'");
  }
  const note = await page.locator('#history-note').textContent();
  await browser.close();
  browser = null;
  await writeFile(join(stage,'frames.txt'),manifest.join('\n')+'\n');
  const ffmpeg = spawnSync('ffmpeg',['-loglevel','error','-f','concat','-i','frames.txt','-r','24',
    '-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-c:v','libvpx-vp9','-cpu-used','4','-threads','2','-pix_fmt','yuv420p','-crf','30','-b:v','0','ring-history.webm'],
    {cwd:stage,stdio:'inherit'});
  if (ffmpeg.error || ffmpeg.status !== 0) throw Error('Replay encoding failed',{cause:ffmpeg.error});
  await rename(join(stage,'ring-history.webm'),join(out,'ring-history.webm'));
  await rename(join(stage,'frame-'+intervals+'.jpg'),join(out,'ring-history.jpg'));
  console.log('Rendered '+length+' steps. '+(note || 'Public timeline loaded.'));
} finally {
  await browser?.close(); await site?.close(); await rm(stage,{recursive:true,force:true});
}

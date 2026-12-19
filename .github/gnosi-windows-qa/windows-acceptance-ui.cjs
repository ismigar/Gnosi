'use strict';
const fs=require('node:fs');const path=require('node:path');
const crypto=require('node:crypto');
const [endpoint,scenario,mode,library,output,playwright]=process.argv.slice(2);
if(!/^ws:\/\/127\.0\.0\.1:[1-9]\d{0,4}\/devtools\/browser\/[A-Za-z0-9-]+$/.test(endpoint))throw Error('Expect an owned loopback debugger only');
if(!['upgrade','fresh'].includes(scenario))throw Error('Unknown acceptance scenario');
const {chromium}=require(playwright);
const marker='GNOSI WINDOWS X64 QA 401';
const before=marker+' before upgrade', edited=marker+' after upgrade', fresh=marker+' fresh install';
const title=scenario==='fresh'?'QA Windows 401 clean note':'QA Windows 401 baseline note';
function markdownBelow(dir){
  const files=[];
  for(const entry of fs.readdirSync(dir,{withFileTypes:true})){
    if(entry.isSymbolicLink())throw Error('Symlink in synthetic vault');
    const p=path.join(dir,entry.name);
    if(entry.isDirectory())files.push(...markdownBelow(p));
    else if(entry.isFile()&&entry.name.endsWith('.md'))files.push(p);
  }
  return files;
}
async function persisted(text){
  for(let i=0;i<140;i++){
    const hits=markdownBelow(library).filter(f=>fs.readFileSync(f,'utf8').includes(text));
    if(hits.length===1)return {relative:path.relative(library,hits[0]),sha256:crypto.createHash('sha256').update(fs.readFileSync(hits[0])).digest('hex')};
    if(hits.length>1)throw Error('Multiple notes with unique fixture text');
    await new Promise(resolve=>setTimeout(resolve,250));
  }
  throw Error('Rendered UI marker did not persist to a synthetic Markdown file');
}
async function dismissCompactVaultSidebar(page){
  const backdrop=page.locator('.vault-shell__backdrop');
  if(await backdrop.isVisible()){
    // This is the app's documented narrow-layout dismissal action. The drawer
    // can render its close button in the DOM while styles hide the button.
    await page.keyboard.press('Escape');
    await backdrop.waitFor({state:'hidden',timeout:5000});
  }
}
async function main(){
  const browser=await chromium.connectOverCDP(endpoint,{timeout:30000});
  const controller=browser.contexts()[0];
  if(!controller)throw Error('No genuine Electron app context');
  let page;
  for(let i=0;i<160;i++){
    page=controller.pages().find(p=>p.url().startsWith('app://gnosi/'));
    if(page)break;
    await new Promise(resolve=>setTimeout(resolve,500));
  }
  if(!page)throw Error('No Gnosi app:// renderer appeared');
  page.setDefaultTimeout(45000);
  const globalToggle=page.locator('button[aria-controls="gnosi-global-navigation"]');
  if(await globalToggle.isVisible() && await globalToggle.getAttribute('aria-expanded')==='false'){
    await globalToggle.click();
  }
  await page.getByRole('link',{name:'My Knowledge',exact:true}).click();
  const vaultToggle=page.locator('button[aria-controls="vault-navigation"]');
  await vaultToggle.waitFor({state:'visible'});
  if(await globalToggle.isVisible() && await globalToggle.getAttribute('aria-expanded')==='true'){
    await globalToggle.click();
  }
  if(await vaultToggle.getAttribute('aria-expanded')==='false'){
    await vaultToggle.click();
  }
  const sidebar=page.locator('#vault-navigation.is-open');
  await sidebar.waitFor({state:'visible'});
  const editor=page.locator('[aria-label="Page content"][contenteditable="true"]');
  async function expectBody(text){
    await editor.getByText(text,{exact:true}).waitFor({state:'visible'});
    return persisted(text);
  }
  async function typeBody(text) {
    await editor.click();
    await editor.press('Control+a');
    await page.keyboard.insertText(text);
    await editor.press('Control+s');
    await editor.press('Tab');
    return expectBody(text);
  }
  const proof={scenario,mode,renderer:page.url()};
  if(mode==='create'){
    await sidebar.getByRole('button',{name:'Add wiki page',exact:true}).click();
    await page.getByRole('textbox',{name:'What name do you want to give it?',exact:true}).fill(title);
    await page.getByRole('button',{name:'Create',exact:true}).click();
    await editor.waitFor({state:'visible'});
    await dismissCompactVaultSidebar(page);
    proof.note=await typeBody(scenario==='fresh'?fresh:before);
  } else {
    const wiki=sidebar.getByRole('button',{name:'Wiki',exact:true});
    await wiki.waitFor({state:'visible'});
    if(await wiki.getAttribute('aria-expanded')==='false'){
      await wiki.click();
    }
    // Both releases render the clickable note row as a div, not a button.
    const noteRow=sidebar.locator('[data-vault-page-id]').filter({
      has:page.getByText(title,{exact:true})
    });
    await noteRow.getByText(title,{exact:true}).click();
    await editor.waitFor({state:'visible'});
    await dismissCompactVaultSidebar(page);
    if(mode==='edit'){
      proof.prior=await expectBody(before);
      proof.note=await typeBody(edited);
      if(proof.prior.relative!==proof.note.relative)throw Error('Upgrade did not edit the existing note');
    }else if(mode==='reopen'){
      proof.note=await expectBody(scenario==='fresh'?fresh:edited);
    }else throw Error('Unknown acceptance operation');
  }
  await page.screenshot({path:output+'.png'});
  fs.writeFileSync(output+'.json',JSON.stringify(proof,null,2),{flag:'wx'});
  const cdp=await browser.newBrowserCDPSession();
  // Closing via Chromium belongs to this dedicated app only; native controller
  // requires clean actual process exit before SQLite reads or restart.
  await cdp.send('Browser.close').catch(error=>{
    if(browser.isConnected())throw error;
  });
}
main().then(()=>process.exit(0),error=>{console.error(error);process.exit(1);});

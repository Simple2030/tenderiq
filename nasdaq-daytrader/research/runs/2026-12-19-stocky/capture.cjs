const {chromium}=require('playwright')
;(async()=>{
const b=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']})
try{
const p=await b.newPage({viewport:{width:1320,height:930}})
p.on('pageerror',e=>{throw e})
await p.goto('file://'+__dirname+'/index.html')
for(const btn of await p.locator('#tabs button').all()){
 const k=await btn.innerText()
 await btn.click()
 for(let i=0;i<4;i++){await p.selectOption('#fund',''+i);if(!await p.locator('#values').innerText().then(x=>x.includes('עבר')))throw Error(k)}
 await p.selectOption('#fund','0')
 await p.screenshot({path:'proof/'+k+'.png',clip:{x:0,y:0,width:1320,height:810}})
}
await p.fill('#query','skfolio')
console.log('filtered',await p.locator('#all tr:visible').count())
await p.setViewportSize({width:390,height:844})
console.log(await p.evaluate(()=>[document.body.scrollWidth,innerWidth,document.querySelectorAll('svg rect').length]))
}finally{await b.close()}
})()

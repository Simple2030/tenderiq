const {chromium}=require('playwright')
;(async()=>{
 const b=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']})
 try{
 const p=await b.newPage({viewport:{width:1320,height:910}})
 p.on('pageerror',e=>{throw e})
 await p.goto('file://'+__dirname+'/index.html')
 for(const btn of await p.locator('#tabs button').all()){
 const k=await btn.innerText();await btn.click()
 if(k.includes('calendars'))await p.locator('#num').fill('2')
 await p.screenshot({path:'proof/'+k+'.png',clip:{x:0,y:0,width:1320,height:790}})
 await p.locator('#num').press('End')
 console.log(k,await p.locator('#count').innerText())
 }
 await p.fill('#search','polars')
 if(await p.locator('#all tr:visible').count()<2)throw Error('search')
 await p.setViewportSize({width:390,height:844})
 console.log('mobile width',await p.evaluate(()=>document.body.scrollWidth))
 }finally{await b.close()}
})()

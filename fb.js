'use strict';
// Firebase bağlantısı. Bu anahtar gizli değildir; erişimi Firestore kuralları belirler.
const FB={KEY:'AIzaSyD_U6o06ba34Pk-qN5AYMv2mU9HIOb_zJk',PROJECT:'beg-canli'};
FB.ROOT='projects/'+FB.PROJECT+'/databases/(default)/documents';
FB.STORE='https://firestore.googleapis.com/v1/'+FB.ROOT;
class FbErr extends Error{constructor(c,h){super(c);this.code=c;this.http=h}
  get dead(){return /^(TOKEN_EXPIRED|USER_NOT_FOUND|USER_DISABLED|INVALID_REFRESH_TOKEN)/.test(this.code)}}
FB.call=async(url,body,token)=>{
  const r=await fetch(url,{method:body?'POST':'GET',cache:'no-store',headers:{...(body&&{'Content-Type':'application/json'}),...(token&&{Authorization:'Bearer '+token})},body:body&&JSON.stringify(body)});
  const j=await r.json().catch(()=>({}));
  if(!r.ok)throw new FbErr(j.error?.message||'HTTP '+r.status,r.status);
  return j;
};
FB.mail=async name=>{
  const d=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(name.trim().toLocaleLowerCase('tr'))));
  return 'u'+[...d.slice(0,16)].map(b=>b.toString(16).padStart(2,'0')).join('')+'@'+FB.PROJECT+'.firebaseapp.com';
};
FB.sign=async(create,email,password)=>{
  const r=await FB.call('https://identitytoolkit.googleapis.com/v1/accounts:'+(create?'signUp':'signInWithPassword')+'?key='+FB.KEY,{email,password,returnSecureToken:true});
  return{uid:r.localId,id:r.idToken,refresh:r.refreshToken,exp:Date.now()+(r.expiresIn-120)*1e3};
};
FB.token=async s=>{
  if(!s.id||Date.now()>s.exp){
    const r=await FB.call('https://securetoken.googleapis.com/v1/token?key='+FB.KEY,{grant_type:'refresh_token',refresh_token:s.refresh});
    Object.assign(s,{uid:r.user_id,id:r.id_token,refresh:r.refresh_token,exp:Date.now()+(r.expires_in-120)*1e3});
  }
  return s.id;
};
FB.user=d=>{const f=d.fields||{},n=k=>+(f[k]?.integerValue||0);
  return{uid:d.name.split('/').pop(),name:f.name?.stringValue||'',status:f.status?.stringValue||'',until:n('until'),created:n('createdAt')}};
FB.mine=async(s,name)=>{
  const t=await FB.token(s);
  try{return FB.user(await FB.call(FB.STORE+'/users/'+s.uid,null,t))}catch(e){if(e.http!==404)throw e}
  return FB.user(await FB.call(FB.STORE+'/users?documentId='+s.uid,{fields:{name:{stringValue:name},status:{stringValue:'bekliyor'},createdAt:{integerValue:String(Date.now())}}},t));
};
FB.list=async s=>{
  const out=[];let p='';
  do{const r=await FB.call(FB.STORE+'/users?pageSize=300'+(p&&'&pageToken='+encodeURIComponent(p)),null,await FB.token(s));
    out.push(...(r.documents||[]).map(FB.user));p=r.nextPageToken||''}while(p);
  return out.sort((a,b)=>b.created-a.created);
};
FB.decide=async(s,uid,status,until)=>FB.call(FB.STORE+':commit',{writes:[{update:{name:FB.ROOT+'/users/'+uid,fields:{status:{stringValue:status},until:{integerValue:String(until)}}},
  updateMask:{fieldPaths:['status','until']},currentDocument:{exists:true}}]},await FB.token(s));
FB.message=e=>{
  if(!(e instanceof FbErr))return e instanceof TypeError?'İnternet bağlantısı kurulamadı':'Beklenmeyen hata';
  const c=e.code;
  if(/^EMAIL_EXISTS/.test(c))return'Bu kullanıcı adı alınmış. Başka ad dene veya giriş yap.';
  if(/^(INVALID_LOGIN|EMAIL_NOT_FOUND|INVALID_PASSWORD|INVALID_EMAIL)/.test(c))return'Ad veya şifre yanlış';
  if(/^(WEAK_PASSWORD|PASSWORD_DOES)/.test(c))return'Şifre en az 6 karakter olmalı';
  if(/^TOO_MANY/.test(c))return'Çok fazla deneme yapıldı. Biraz bekleyip tekrar dene.';
  if(/^USER_DISABLED/.test(c))return'Bu hesap kapatılmış';
  if(e.http===403)return'Bu hesabın yetkisi yok';
  return'Sunucu hatası: '+c;
};

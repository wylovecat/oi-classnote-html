
(function(){
  var NQ=6;
  var board=document.getElementById('qp-board');
  var stEl=document.getElementById('qp-status');
  var msgEl=document.getElementById('qp-msg');
  var undoBtn=document.getElementById('qp-undo');
  var resetBtn=document.getElementById('qp-reset');
  var maskWrap=document.getElementById('qp-masks');
  var queens=[];
  var msg='点击第 1 行的虚线格，放下第一颗棋子';

  function calcMasks(row){
    var col=0,lv=0,rv=0;
    for(var i=0;i<queens.length;i++){
      var q=queens[i],d=row-q.r;
      col|=1<<q.c;
      var lp=q.c+d,rp=q.c-d;
      if(lp>=0&&lp<NQ) lv|=1<<lp;
      if(rp>=0&&rp<NQ) rv|=1<<rp;
    }
    return {col:col,lv:lv,rv:rv};
  }
  function render(){
    var row=queens.length,done=row>=NQ;
    var m=calcMasks(row),atk=m.col|m.lv|m.rv;
    board.innerHTML='';
    for(var r=0;r<NQ;r++){
      for(var c=0;c<NQ;c++){
        (function(r,c){
          var b=document.createElement('button');
          b.type='button';
          b.className='qp-cell '+(((r+c)%2)?'alt':'base');
          var isQ=false;
          for(var i=0;i<queens.length;i++){ if(queens[i].r===r&&queens[i].c===c){isQ=true;break;} }
          if(isQ){ b.classList.add('q'); b.textContent='♛'; b.disabled=true; }
          else if(!done&&r===row){
            b.classList.add('cur');
            if((atk>>c)&1){
              b.classList.add('atk'); b.innerHTML='&times;';
              b.addEventListener('click',function(){
                msg='✕ 这个格子与已有棋子同列或同对角线';
                msgEl.className='qp-msg err'; msgEl.textContent=msg;
              });
            }else{
              b.classList.add('free');
              b.addEventListener('click',function(){
                queens.push({r:r,c:c});
                msg=(r+1===NQ)?'✓ 放满 6 行，构成一个合法方案！':'✓ 第 '+(r+1)+' 行放在第 '+(c+1)+' 列，掩码已更新';
                render();
              });
            }
          }else{ b.classList.add('idle'); b.disabled=true; }
          board.appendChild(b);
        })(r,c);
      }
    }
    board.classList.toggle('win',done);
    stEl.textContent=done?'6 行全部放好 ✓':('第 '+(row+1)+' 行 · 虚线格可放，红格已被攻击');
    maskWrap.innerHTML='';
    var defs=[['列 col',m.col,0],['左倾 lv',m.lv,1],['右倾 rv',m.rv,1]];
    defs.forEach(function(d){
      var rowEl=document.createElement('div'); rowEl.className='qp-mrow';
      var lab=document.createElement('span'); lab.className='qp-mlab'; lab.textContent=d[0];
      var bits=document.createElement('div'); bits.className='qp-bits';
      for(var i=NQ-1;i>=0;i--){
        var bit=document.createElement('span');
        bit.className='qp-bit'+(((d[1]>>i)&1)?(' on'+(d[2]?' dg':'')):'');
        bit.textContent=((d[1]>>i)&1)?'1':'0';
        bits.appendChild(bit);
      }
      rowEl.appendChild(lab); rowEl.appendChild(bits); maskWrap.appendChild(rowEl);
    });
    msgEl.textContent=msg;
    undoBtn.disabled=queens.length===0;
  }
  undoBtn.addEventListener('click',function(){
    if(queens.length){ var q=queens.pop(); msg='已撤销第 '+(q.r+1)+' 行的棋子'; msgEl.className='qp-msg'; render(); }
  });
  resetBtn.addEventListener('click',function(){
    queens=[]; msg='点击第 1 行的虚线格，放下第一颗棋子'; msgEl.className='qp-msg'; render();
  });
  render();
})();

(function(){
  var inX=document.getElementById('fp-x'),inN=document.getElementById('fp-n'),inP=document.getElementById('fp-p');
  var bitsEl=document.getElementById('fp-bits'),ptrEl=document.getElementById('fp-ptr');
  var ansEl=document.getElementById('fp-ans'),xEl=document.getElementById('fp-xv'),nEl=document.getElementById('fp-nv');
  var ansCard=document.getElementById('fp-ans-card');
  var logEl=document.getElementById('fp-log');
  var stepBtn=document.getElementById('fp-step'),allBtn=document.getElementById('fp-run'),resetBtn=document.getElementById('fp-reset');
  var X0,N0,P,ans,x,n,steps,done,logs=[];
  function clamp(v,a,b){ v=parseInt(v,10); if(isNaN(v)) v=a; return Math.max(a,Math.min(b,v)); }
  function bin(v){ return v.toString(2); }
  function log(s){ logs.push(s); if(logs.length>40) logs.shift(); }
  function init(){
    X0=clamp(inX.value,2,9); N0=clamp(inN.value,1,255); P=clamp(inP.value,2,9999999);
    inX.value=X0; inN.value=N0; inP.value=P;
    ans=1; x=X0; n=N0; steps=0; done=false; logs=[];
    log('初始：ans = 1，x = '+X0+'，n = '+N0+'（'+bin(N0)+'），模 p = '+P);
    render();
  }
  function doStep(){
    if(done) return;
    var b=n&1;
    if(b){
      var o=ans; ans=ans*x%P;
      log('n & 1 = 1 → ans = '+o+' × '+x+' mod '+P+' = '+ans);
      ansCard.classList.remove('bump'); void ansCard.offsetWidth; ansCard.classList.add('bump');
    }else{
      log('n & 1 = 0 → 这位是 0，ans 保持 '+ans);
    }
    var ox=x; x=x*x%P;
    log('x 平方：x = '+ox+'² mod '+P+' = '+x);
    n>>=1; steps++;
    if(n===0){ done=true; log('n 右移后变 0，循环结束 → '+X0+'^'+N0+' mod '+P+' = '+ans); }
    else{ log('n 右移 → '+n+'（'+bin(n)+'）'); }
    render();
  }
  function render(){
    var s=bin(N0).split(''),len=s.length;
    bitsEl.innerHTML='';
    for(var i=0;i<len;i++){
      var cell=document.createElement('span'); cell.className='fp-bit';
      var power=len-1-i;
      if(power<steps) cell.classList.add('used');
      else if(power===steps&&!done) cell.classList.add('cur');
      cell.textContent=s[i];
      bitsEl.appendChild(cell);
    }
    ptrEl.textContent=done?'n 的每一位都处理完了':'指针指向最右边这位（最低位），每步右移一位';
    ansEl.textContent=ans; xEl.textContent=x;
    nEl.textContent=done?'0 · 结束':(n+' · '+bin(n));
    logEl.innerHTML=logs.map(function(l){ return '<div class="l">'+l+'</div>'; }).join('');
    logEl.scrollTop=logEl.scrollHeight;
    stepBtn.disabled=done; allBtn.disabled=done;
  }
  stepBtn.addEventListener('click',doStep);
  allBtn.addEventListener('click',function(){ var g=0; while(!done&&g<40){ doStep(); g++; } });
  resetBtn.addEventListener('click',init);
  [inX,inN,inP].forEach(function(el){ el.addEventListener('change',init); });
  init();
})();

// Decorative landscape, independent of the benchmark measurements.
// Draw at display resolution on resize, with no background animation loop.
(() => {
  const canvas = document.querySelector('#surface');
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const W = 900, H = 440;
  const {sin, cos, exp, pow, PI} = Math;
  const bell = x => exp(-x*x);
  const line = (x,y,X,Y) => {
    ctx.beginPath();
    ctx.moveTo(x,y);
    ctx.lineTo(X,Y);
    ctx.stroke();
  };
  function dot(x,y,r,c) {
    ctx.fillStyle = c;
    ctx.beginPath();
    ctx.arc(x,y,r,0,2*PI);
    ctx.fill();
  }
  function glow(x,y,r,c) {
    const g = ctx.createRadialGradient(x,y,0,x,y,r);
    g.addColorStop(0,c);
    g.addColorStop(1,'transparent');
    ctx.fillStyle=g;
    ctx.fillRect(x-r,y-r,2*r,2*r);
  }

  function grid(random) {
    ctx.lineWidth = 0.7;
    ctx.strokeStyle = '#6a9f9a3b';
    for(let x=4;x<W;x+=48) line(x,0,x,H);
    for(let y=8;y<H;y+=48) line(0,y,W,y);
    ctx.strokeStyle = '#5caaa06b';
    for(let x=100;x<W;x+=144) {
      for(let y=56;y<H;y+=144) {
        line(x-2.7,y,x+2.7,y); line(x,y-2.7,x,y+2.7);
      }
    }
    for (let k=0;k<1450;k++) {
      dot(175+random()*770,25+random()*390,random()*.85,random()>.35?'#168f8270':'#679eb05b');
    }
    let last=245;
    for (let i=0;i<69;i++) {
      const x=169+i*11.3;
      const next=228 - 1.85*i + 32*sin(i*.28) + 15*sin(i*.75) + 40*random() - 20;
      ctx.fillStyle = ctx.strokeStyle = next<last ? '#48cfab52' : '#8ab4ce43';
      ctx.lineWidth=1;
      const min=Math.min(next,last),max=Math.max(next,last);
      line(x,min-random()*24-5,x,max+random()*24+5);
      ctx.fillRect(x-2.6,min,5.2,Math.max(max-min,1.5));
      last=next;
    }
  }

  // Each cross-section is a moving mixture of ridges. The foreground gradually
  // occludes the far side. A second, oblique family of lines tracks depth.
  function height(x,z) {
    const peak = 225*bell((x-512-155*z)/95)*bell((z-.39)/.34);
    const front = 135*bell((x-795+144*z)/127)*bell((z-.91)/.3);
    const left = 86*bell((x-270-140*z)/108)*bell((z-.53)/.38);
    const right = 114*bell((x-930+100*z)/115)*bell((z-.27)/.5);
    const detail=sin(x*.029+z*6)*8+cos(x*.063-z*6)*2+sin(x*.012+z*9)*18;
    return 233+z*188 - peak-front-left-right+detail;
  }
  function surface() {
    const rows=94;
    for(let j=0;j<=rows;j++) {
      const z=j/rows;
      const lit=bell((z-.34)/.22);
      ctx.beginPath();
      for(let x=0;x<=W;x+=2) ctx.lineTo(x,height(x,z));
      ctx.save();
      ctx.lineWidth = j%5===0 ? .94 : .68;
      const stroke=ctx.createLinearGradient(140,0,900,0);
      stroke.addColorStop(0,'#118e9d');
      stroke.addColorStop(.34,'#22b7b7');
      stroke.addColorStop(.62,lit>.4?'#78ffce':'#39e6bb');
      stroke.addColorStop(1,'#198baf');
      ctx.strokeStyle=stroke;
      ctx.globalAlpha=(.45+lit*.38)*(1-pow(z,9));
      ctx.stroke();
      ctx.restore();
      ctx.lineTo(W,H+60); ctx.lineTo(0,H+60);
      ctx.fillStyle='rgba(113,181,169,0.08)';
      ctx.fill();
    }
    ctx.globalCompositeOperation='lighter';
    for(let i=0;i<126;i++) {
      const offset = i*8.2;
      for(let j=0;j<rows;j++) {
        const z=j/rows, z2=(j+1)/rows;
        const x=offset+z*(offset-640)*.44-z*87;
        const X=offset+z2*(offset-640)*.44-z2*87;
        const y=height(x,z), Y=height(X,z2);
        if(y>Y+1 || x<0 || X>W) continue;
        const bright=bell((z-.38)/.24);
        ctx.lineWidth=.53;
        ctx.strokeStyle='rgba(11,145,125,'+(.11+.19*bright)+')';
        line(x,y,X,Y);
        if(j%2===0) dot(x,y,.65, 'rgba(22,166,139,'+(.25+.4*bright)+')');
      }
    }
    ctx.globalCompositeOperation='source-over';
  }
  function marks() {
    for (const [x,z] of [[365,.5],[565,.34],[712,.74],[825,.28]]) {
      const y=height(x,z);
      ctx.strokeStyle='#78edcc99';
      ctx.setLineDash([2,5]);
      ctx.lineWidth=.85;
      line(x,35,x,H-43);
      ctx.setLineDash([]);
      glow(x,y,24,'#4dffbb75');
      dot(x,y,6.5,'#49ffbc32');
      dot(x,y,3,'#aaffde');
      dot(x,y,1.6,'#fff');
    }
  }
  function render() {
    const scale=Math.min(window.devicePixelRatio || 1,2.5);
    canvas.width=canvas.clientWidth*scale;
    canvas.height=canvas.clientHeight*scale;
    ctx.scale(canvas.width/W,canvas.height/H);
    let seed=84;
    const random=()=>((seed=seed*16807%2147483647)/2147483647);
    glow(601,171,305,'#81d7c14a');
    glow(370,305,250,'#9bc9e84a');
    grid(random);
    surface();
    marks();
  }
  const resize = new ResizeObserver(render);
  resize.observe(canvas);
})();

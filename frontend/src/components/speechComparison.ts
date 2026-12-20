// Keep private reference text in the browser, independent of recognition.
export function tokens(text:string){
  const normalized=text.normalize('NFC').toLowerCase()
    .replace(/[०-९]/g,d=>String(d.charCodeAt(0)-0x966))
    .replace(/[’']/g,'').replace(/(\d),(?=\d)/g,'$1');
  return normalized.match(/[+-]?\d+(?:\.\d+)?|[%₹$€£]|[\p{L}\p{M}\p{N}]+/gu)??[];
}

export function compareWords(reference:string,transcript:string){
  const expected=tokens(reference), heard=tokens(transcript);
  if(!expected.length)return;
  // Word edit distance. Reuse a single row to keep long edits cheap.
  const costs=Array.from({length:heard.length+1},(_,i)=>i);
  for(let i=1;i<=expected.length;i++){
    let diagonal=costs[0];
    costs[0]=i;
    for(let j=1;j<=heard.length;j++){
      const current=costs[j];
      costs[j]=expected[i-1]===heard[j-1]?diagonal:1+Math.min(diagonal,current,costs[j-1]);
      diagonal=current;
    }
  }
  return {edits:costs[heard.length],count:expected.length};
}

function stamp(seconds:number){
  const ms=Math.round(seconds*1000);
  const pad=(n:number)=>String(n).padStart(2,'0');
  return pad(Math.floor(ms/3600000))+':'+pad(Math.floor(ms/60000)%60)+':'+pad(Math.floor(ms/1000)%60)+','+String(ms%1000).padStart(3,'0');
}

export function excerptSrt(lines:{start:number;end:number;text:string}[]){
  return lines.filter(line=>line.text.trim()).map((line,i)=>
    [i+1,stamp(line.start)+' --> '+stamp(line.end),line.text.trim().replace(/\s+/g,' '),''].join('\n')
  ).join('\n');
}

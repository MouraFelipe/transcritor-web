// Junta o som em blocos de 256 ms (16 kHz) e manda para a página.
class Gravador extends AudioWorkletProcessor {
  constructor(){ super(); this.bloco = new Float32Array(4096); this.n = 0; }
  process(entradas){
    const canal = entradas[0][0];
    for (let i = 0; i < 128; i++){
      this.bloco[this.n++] = canal ? canal[i] : 0;
      if (this.n === this.bloco.length){ this.port.postMessage(this.bloco.slice()); this.n = 0; }
    }
    return true;
  }
}
registerProcessor('gravador', Gravador);

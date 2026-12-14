const fs = require('fs');
const path = require('path');
const D = require('docx');
const { Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, AlignmentType,
  ImageRun, Header, Footer, PageNumber, BorderStyle, ShadingType, LevelFormat, VerticalAlign, PageBreak } = D;

const S = process.argv[2];             // pasta das telas
const OUT = process.argv[3];
const FONT = 'Arial';
const W = 9638;                        // largura útil A4 com margens de 1,7 cm (DXA)
const bd = { style: BorderStyle.SINGLE, size: 4, color: '000000' };
const borders = { top: bd, bottom: bd, left: bd, right: bd };

function pngSize(file) {
  const b = fs.readFileSync(file);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
}
const t = (text, o = {}) => new TextRun({ text, font: FONT, size: o.size || 21, bold: o.bold, italics: o.italics, color: o.color });
const mono = (text, o = {}) => new TextRun({ text, font: 'Courier New', size: o.size || 19, bold: o.bold });
function runs(s) {           // **negrito** e `mono`
  const out = [];
  s.split(/(\*\*[^*]+\*\*|`[^`]+`)/).forEach(p => {
    if (!p) return;
    if (p.startsWith('**')) out.push(t(p.slice(2, -2), { bold: true }));
    else if (p.startsWith('`')) out.push(mono(p.slice(1, -1), { bold: true }));
    else out.push(t(p));
  });
  return out;
}
const P = (s, o = {}) => new Paragraph({ children: runs(s), alignment: o.align || AlignmentType.JUSTIFIED,
  spacing: { after: o.after ?? 120, line: 264 }, keepNext: o.keepNext });
const H1 = s => new Paragraph({ children: [t(s, { bold: true, size: 24 })], spacing: { before: 200, after: 100 }, keepNext: true });
const H2 = s => new Paragraph({ children: [t(s, { bold: true, size: 22 })], spacing: { before: 160, after: 80 }, keepNext: true });
const CAP = s => new Paragraph({ children: [t(s, { bold: true, size: 19 })], alignment: AlignmentType.CENTER, spacing: { before: 120, after: 80 }, keepNext: true });
const NUM = (s, ref, lvl = 0) => new Paragraph({ children: runs(s), numbering: { reference: ref, level: lvl },
  alignment: AlignmentType.JUSTIFIED, spacing: { after: 80, line: 264 } });
const BUL = s => new Paragraph({ children: runs(s), numbering: { reference: 'bul', level: 0 },
  alignment: AlignmentType.JUSTIFIED, spacing: { after: 60, line: 264 } });
const CODE = s => new Paragraph({ children: [mono(s)], indent: { left: 720 }, spacing: { after: 0 } });
function IMG(file, widthIn) {
  const { w, h } = pngSize(path.join(S, file));
  const px = Math.round(widthIn * 96);
  return new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 160 },
    children: [new ImageRun({ type: 'png', data: fs.readFileSync(path.join(S, file)),
      transformation: { width: px, height: Math.round(px * h / w) } })] });
}
function cell(content, width, o = {}) {
  const paras = (Array.isArray(content) ? content : [content]).map(c => typeof c === 'string'
    ? new Paragraph({ children: o.mono ? [mono(c)] : (o.bold ? [t(c, { bold: true, size: o.size || 19 })] : runs(c).map(r => r)),
        alignment: o.align || AlignmentType.LEFT, spacing: { after: 0 } }) : c);
  return new TableCell({ children: paras, width: { size: width, type: WidthType.DXA }, borders,
    verticalAlign: o.v || VerticalAlign.CENTER, columnSpan: o.span, rowSpan: o.rowSpan,
    shading: o.fill ? { fill: o.fill, type: ShadingType.CLEAR, color: 'auto' } : undefined,
    margins: { top: 50, bottom: 50, left: 90, right: 90 } });
}
function table(widths, head, rows, o = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  return new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    alignment: AlignmentType.CENTER,
    rows: [new TableRow({ tableHeader: true, children: head.map((h, i) => cell(h, widths[i], { bold: true, fill: 'D9D9D9', align: AlignmentType.CENTER })) }),
      ...rows.map(r => new TableRow({ cantSplit: true, children: r.map((c, i) => cell(c, widths[i],
        { align: (o.center || []).includes(i) ? AlignmentType.CENTER : AlignmentType.LEFT, mono: (o.mono || []).includes(i) })) }))] });
}
const spacer = () => new Paragraph({ children: [], spacing: { after: 60 } });

// ---------------------------------------------------------------- cabeçalho / rodapé
const TITLE = 'TÍTULO: PROCEDIMENTO DE CONFIGURAÇÃO DA VELOCIDADE DE RESET (RPS/RTS) DO PAN-TILT FLIR PTU-D300E COM O PAN-TILT CONFIG';
const hw = [4400, 1746, 1746, 1746];
const header = new Header({ children: [new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: hw, rows: [
  new TableRow({ children: [cell('', hw[0], { rowSpan: 3 }), cell(TITLE, hw[1] * 3, { span: 3, bold: true, size: 18 })] }),
  new TableRow({ children: [cell('TIPO: PTC', hw[1], { size: 18 }), cell('REVISÃO: 01', hw[2]), cell('FOLHA:', hw[3])] }),
  new TableRow({ children: [cell('CÓDIGO:', hw[1] + hw[2], { span: 2 }), cell('PN:', hw[3])] }),
] }), new Paragraph({ children: [], spacing: { after: 120 } })] });
const fw = [2300, 2300, 3038, 2000];
const pag = new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0 }, children: [
  t('PÁGINA', { bold: true, size: 18 }), new TextRun({ break: 1 }),
  new TextRun({ children: [PageNumber.CURRENT, ' / ', PageNumber.TOTAL_PAGES], font: FONT, size: 19 })] });
const footer = new Footer({ children: [new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: fw, rows: [
  new TableRow({ children: [
    cell([new Paragraph({ children: [t('FEITO POR', { bold: true, size: 18 })] }), new Paragraph({ spacing: { before: 200 }, children: [t('DATA:', { size: 18 })] })], fw[0], { v: VerticalAlign.TOP }),
    cell([new Paragraph({ children: [t('APROVADO POR', { bold: true, size: 18 })] }), new Paragraph({ spacing: { before: 200 }, children: [t('DATA:', { size: 18 })] })], fw[1], { v: VerticalAlign.TOP }),
    cell([new Paragraph({ children: [t('PROJETO/CONTRATO', { bold: true, size: 18 })] }), new Paragraph({ spacing: { before: 200 }, children: [t('Pan-tilt FLIR PTU-D300E — Avibras Aeroco', { size: 18 })] })], fw[2], { v: VerticalAlign.TOP }),
    cell([pag], fw[3]),
  ] })] })] });

// ---------------------------------------------------------------- conteúdo
// Redação voltada à execução: um passo por ação, verbo no infinitivo (imperativo
// de procedimento) no início, numeração contínua do começo ao fim e, logo abaixo
// do passo, o que conferir antes de seguir.
const box = (title, text, fill) => new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [W], rows: [new TableRow({ cantSplit: true, children: [
  cell([new Paragraph({ children: [t(title, { bold: true })], spacing: { after: 40 } }),
        ...[].concat(text).map(x => new Paragraph({ children: runs(x), alignment: AlignmentType.JUSTIFIED, spacing: { after: 40, line: 264 } }))], W, { fill })] })] });
const STEP = s => new Paragraph({ children: runs(s), numbering: { reference: 'passo', level: 0 },
  alignment: AlignmentType.LEFT, spacing: { before: 60, after: 40, line: 264 }, keepNext: true });
const VER = s => new Paragraph({ children: [t('Verificar: ', { bold: true, color: '1F4E79' }), ...runs(s)],
  indent: { left: 900 }, spacing: { after: 100, line: 264 } });
const OBS = s => new Paragraph({ children: [t('Obs.: ', { italics: true }), ...runs(s)],
  indent: { left: 900 }, spacing: { after: 100, line: 264 } });

const body = [
  H1('1. OBJETIVO'),
  P('Configurar a velocidade de reset do tilt (RTS) e do pan (RPS) do pan-tilt FLIR PTU-D300E em 500 posições/s pela RS-485, com o software PAN-TILT CONFIG 0.3.0, gravar os valores como padrão de inicialização (DS) e conferi-los após religar a alimentação.'),
  box('ATENÇÃO', [
    '**Movimento sem aviso:** ao ser energizado ou resetado, o PTU leva os dois eixos até os limites de curso. Manter o curso livre de pessoas, cabos e obstáculos durante todo o procedimento.',
    '**DS grava tudo:** o DS grava como padrão **todos** os parâmetros em vigor, não só RTS e RPS. Não alterar nenhum outro parâmetro nesta sessão.',
  ], 'FDE9D9'),
  spacer(),
  box('NOTA SOBRE AS FIGURAS', 'As telas do PAN-TILT CONFIG (Figuras 3 a 9) foram geradas com o programa real ligado a um PTU **emulado**, que repete as respostas registradas no procedimento com Docklight (firmware v3.5.0). Horários e porta mostrados são dessa geração. Substituir pelas capturas da primeira execução no equipamento real.', 'FFF2CC'),
  spacer(),
  H1('2. EQUIPAMENTOS E MATERIAIS'),
  CAP('Tabela 1: Equipamentos e materiais'),
  table([900, 5638, 1300, 1800], ['ITEM', 'DESCRIÇÃO', 'QUANT.', 'CÓDIGO'], [
    ['1', 'Posicionador pan-tilt FLIR PTU-D300E', '1', '—'],
    ['2', 'Fonte de alimentação CC Keysight N5766A', '1', '—'],
    ['3', 'Notebook Windows 10/11 64 bits com o PAN-TILT CONFIG 0.3.0 (versão portátil)', '1', '—'],
    ['4', 'Conversor USB/RS-485 Black Box SP390A-R2, com cabo até a porta host do PTU', '1', '—'],
  ], { center: [0, 2, 3] }),
  spacer(),
  CAP('Figura 1: Diagrama em blocos do setup'),
  new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [1700, 700, 1700, 800, 1500, 500, 2738], rows: [new TableRow({ cantSplit: true, children: [
    cell('Notebook Windows (PAN-TILT CONFIG)', 1700, { align: AlignmentType.CENTER }),
    new TableCell({ width: { size: 700, type: WidthType.DXA }, verticalAlign: VerticalAlign.CENTER, children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [t('→ USB →', { size: 18 })] })] }),
    cell('Conversor Black Box SP390A-R2', 1700, { align: AlignmentType.CENTER }),
    new TableCell({ width: { size: 800, type: WidthType.DXA }, verticalAlign: VerticalAlign.CENTER, children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [t('→ A, B, GND →', { size: 18 })] })] }),
    cell('Cabo de par trançado', 1500, { align: AlignmentType.CENTER }),
    new TableCell({ width: { size: 500, type: WidthType.DXA }, verticalAlign: VerticalAlign.CENTER, children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [t('→', { size: 18 })] })] }),
    cell('PTU-D300E (porta host) + fonte Keysight N5766A', 2738, { align: AlignmentType.CENTER }),
  ] })] }),
  spacer(),
  CAP('Tabela 2: Ligação do conversor à porta host RS-485 do PTU (preencher com a pinagem do manual)'),
  table([3200, 3200, 3238], ['SINAL', 'CONVERSOR SP390A-R2 (TERMINAL)', 'PTU-D300E (CONECTOR HOST — PINO)'], [
    ['Dados + (B / D+)', '', ''], ['Dados − (A / D−)', '', ''], ['Terra de referência (GND)', '', '']]),

  new Paragraph({ children: [new PageBreak()] }),
  H1('3. PREPARAÇÃO'),
  STEP('**Desligar** a saída da fonte (OUTPUT OFF).'),
  STEP('**Conferir** que o curso completo dos dois eixos está livre.'),
  STEP('**Ligar** o conversor SP390A-R2 à porta host do PTU conforme a Tabela 2.'),
  STEP('**Conectar** o conversor a uma porta USB do notebook.'),
  STEP('**Abrir** o Gerenciador de Dispositivos (tecla Windows + X → Gerenciador de Dispositivos).'),
  STEP('**Expandir** "Portas (COM e LPT)" e **anotar** a porta "USB Serial Port (COMx)".'),
  VER('o conversor aparece como USB Serial Port. Na Figura 2, é a COM10.'),
  CAP('Figura 2: Gerenciador de Dispositivos — conversor como USB Serial Port (COM10)'),
  IMG('f2_gerenciador.png', 4.4),
  STEP('**Ajustar** a fonte conforme o manual do PTU e **ligar** a saída (OUTPUT ON).'),
  STEP('**Aguardar** os eixos pararem (fim do ciclo de reset).'),
  STEP('Somente na primeira vez: **descompactar** o PAN-TILT CONFIG numa pasta local e **executar** Autoteste.bat.'),
  VER('aparece **AUTOTESTE OK**. Caso contrário, ver a Tabela 4.'),
  STEP('**Abrir** o programa por **PAN-TILT CONFIG.bat**.'),
  OBS('se aparecer o aviso do SmartScreen, clicar em Mais informações → Executar assim mesmo.'),
  CAP('Figura 3: PAN-TILT CONFIG — janela principal, comunicação parada'),
  IMG('f3_janela.png', 6.3),
  STEP('Na barra superior, **selecionar** em **Porta** a COM anotada no passo 6.'),
  OBS('se a COM não estiver na lista, clicar no botão de atualizar ao lado.'),
  STEP('**Selecionar** **Baud** = 9600.'),
  VER('a barra mostra "8-N-1 · sem fluxo" (fixo, nada a configurar) — Figura 4.'),
  CAP('Figura 4: Barra superior — Porta, Baud, 8-N-1 sem fluxo, Iniciar comunicação, Log em arquivo, GRAVAR NO PTU (DS), PARAR'),
  IMG('f4_barra.png', 6.5),
  STEP('**Clicar** em **Log em arquivo**, **trocar** "SN" no nome pelo nº de série do PTU e **clicar** em Salvar.'),
  VER('a barra de status mostra "Log: PTU-D300E_<nº de série>_<data>_<hora>.txt".'),
  STEP('**Clicar** em **Iniciar comunicação**.'),
  VER('o botão passa a "Parar comunicação", GRAVAR NO PTU (DS) e PARAR ficam ativos e a barra de status mostra a porta e "9600 8N1" (Figura 5).'),
  CAP('Figura 5: Comunicação iniciada e log ativo'),
  IMG('f5_iniciado.png', 6.3),
  box('COMO ENVIAR UM COMANDO (válido para todos os passos seguintes)', [
    '**Clicar** no campo **Teclado**, **digitar** o comando inteiro e **pressionar Enter**. Nada vai ao PTU antes do Enter: corrigir erros com Backspace.',
    'Cada comando aparece em [TX] (laranja), depois o eco em [RX] (azul) e a resposta em [RX]. Resposta com "*" = aceito. Resposta com "!" = erro (linha em vermelho): digitar o comando inteiro de novo.',
  ], 'EDEDED'),

  H1('4. CONFIGURAÇÃO'),
  STEP('**Digitar** `RTS500` e **pressionar Enter**.'),
  VER('resposta "*".'),
  STEP('**Digitar** `RPS500` e **pressionar Enter**.'),
  VER('resposta "*".'),
  STEP('**Digitar** `RTS` e **pressionar Enter**.'),
  VER('resposta "* Tilt reset speed is 500" (Figura 6). Se for outro valor, voltar ao passo 15.'),
  CAP('Figura 6: Passos 15 a 17 — RTS500, RPS500 e RTS com as respostas do PTU (destacadas)'),
  IMG('f6_passos1a3_c.png', 6.3),
  STEP('**Digitar** `RPS` e **pressionar Enter**.'),
  VER('resposta "* Pan reset speed is 500". Se for outro valor, voltar ao passo 16.'),
  STEP('**Digitar** `DS` e **pressionar Enter** (ou **clicar** em **GRAVAR NO PTU (DS)**).'),
  STEP('Na janela de confirmação (Figura 7), **clicar** em **Sim**.'),
  VER('resposta "*" (Figura 8).'),
  CAP('Figura 7: Confirmação antes de enviar o DS'),
  IMG('f7_confirma_ds.png', 3.4),
  CAP('Figura 8: Passos 18 a 20 — RPS ("Pan reset speed is 500") e DS ("*")'),
  IMG('f8_passos4e5_c.png', 6.3),
  STEP('**Aguardar** alguns segundos antes de desligar a fonte, para a gravação terminar.'),

  H1('5. CONFERÊNCIA APÓS RELIGAR'),
  STEP('**Conferir** que o curso está livre.'),
  STEP('**Desligar** a saída da fonte (OUTPUT OFF), **aguardar** cerca de 10 s e **ligar** de novo (OUTPUT ON). Não parar a comunicação no programa.'),
  VER('o PTU envia alguns caracteres sem sentido (<NUL>, ?), normal na partida, e depois:'),
  CODE('### PAN-TILT CONTROLLER'),
  CODE('### v3.5.0, (C)2010-2017 FLIR Systems, Inc., All Rights Reserved'),
  CODE('Initializing...!T!T!P!P*'),
  spacer(),
  STEP('**Aguardar** o "*" final e os eixos pararem.'),
  STEP('**Anotar** a versão do firmware na Tabela 3.'),
  STEP('**Digitar** `RTS` e **pressionar Enter**.'),
  VER('resposta "* Tilt reset speed is 500".'),
  STEP('**Digitar** `RPS` e **pressionar Enter**.'),
  VER('resposta "* Pan reset speed is 500" (Figura 9). Se algum valor não for 500, o DS não gravou: repetir a partir do passo 15.'),
  CAP('Figura 9: Passos 23 a 27 — partida do PTU (firmware v3.5.0), RTS e RPS com 500'),
  IMG('f9_partida_c.png', 6.3),

  H1('6. ENCERRAMENTO'),
  STEP('**Clicar** em **Parar comunicação**.'),
  STEP('**Clicar** em **Log em arquivo** para fechar o registro.'),
  STEP('**Preencher** a Tabela 3 e **arquivar** junto com o arquivo de log.'),
  STEP('**Desligar** a saída da fonte, se for o caso, e **desconectar** o conversor.'),

  H1('7. FOLHA DE EXECUÇÃO'),
  CAP('Tabela 3: Folha de execução — marcar cada passo ao concluir'),
  table([950, 2250, 3150, 2338, 950], ['PASSO', 'AÇÃO', 'RESULTADO ESPERADO', 'RESULTADO OBTIDO', 'OK?'], [
    ['9', 'Autoteste.bat (1ª vez)', 'AUTOTESTE OK', '', ''],
    ['14', 'Iniciar comunicação', 'Porta e 9600 8N1 na barra', '', ''],
    ['15', 'RTS500', '*', '', ''],
    ['16', 'RPS500', '*', '', ''],
    ['17', 'RTS', '* Tilt reset speed is 500', '', ''],
    ['18', 'RPS', '* Pan reset speed is 500', '', ''],
    ['19–20', 'DS + Sim', '*', '', ''],
    ['23', 'Religar a fonte', 'Initializing... terminado em *', 'Firmware: v_______', ''],
    ['26', 'RTS', '* Tilt reset speed is 500', '', ''],
    ['27', 'RPS', '* Pan reset speed is 500', '', ''],
  ], { center: [0, 4], mono: [2] }),
  spacer(),
  P('Nº de série do PTU: ____________________   Executado por: ____________________   Data: ____/____/______', { align: AlignmentType.LEFT }),

  H1('8. RESOLUÇÃO DE PROBLEMAS'),
  CAP('Tabela 4: Resolução de problemas'),
  table([3000, 6638], ['SINTOMA', 'AÇÃO'], [
    ['A COM não aparece na lista', 'Reconectar o conversor. Conferir no Gerenciador de Dispositivos. Clicar no botão de atualizar a lista.'],
    ['"Não foi possível iniciar"', 'Fechar outro programa que use a porta (por exemplo, o Docklight). Conferir a COM. Clicar de novo em Iniciar comunicação.'],
    ['"Clique em Iniciar comunicação primeiro"', 'Clicar em Iniciar comunicação.'],
    ['[TX] aparece, mas sem eco nem resposta', 'Verificar, nesta ordem: PTU energizado; COM correta; Baud 9600; GND ligado. Inverter os fios A e B.'],
    ['Caracteres ilegíveis', 'Clicar em Parar comunicação. Testar Baud 19200, 38400, 57600 e 115200, iniciando a comunicação a cada tentativa.'],
    ['Resposta "!" (vermelho)', 'Digitar o comando inteiro de novo. Se persistir no RTS500/RPS500, conferir o limite de velocidade no manual.'],
    ['<NUL>, ? e outros ao religar', 'Nenhuma: é normal. Aguardar o "*" de Initializing... (Figura 9).'],
    ['Valores voltam ao anterior após religar', 'Repetir os passos 15 a 21, clicando em Sim na confirmação do DS e aguardando antes de desligar.'],
    ['Outros parâmetros mudaram após o DS', 'Restaurar o valor correto do parâmetro e enviar DS de novo.'],
    ['DS e PARAR em cinza', 'Clicar em Iniciar comunicação.'],
    ['Autoteste.bat sem AUTOTESTE OK', 'Descompactar de novo numa pasta local (não executar de dentro do .zip) e repetir. Na versão em partes: extrair todas as partes no mesmo destino.'],
  ]),
];

const numbering = { config: [
  { reference: 'bul', levels: [{ level: 0, format: LevelFormat.BULLET, text: '●', alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 720, hanging: 360 } }, run: { font: FONT, size: 16 } } }] },
  { reference: 'passo', levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 540, hanging: 540 } }, run: { font: FONT, bold: true } } }] },
] };

const doc = new Document({
  title: 'Procedimento de configuração da velocidade de reset (RTS/RPS) do PTU-D300E com o PAN-TILT CONFIG',
  creator: 'PAN-TILT CONFIG',
  styles: { default: { document: { run: { font: FONT, size: 21 } } } },
  numbering,
  sections: [{ properties: { page: { size: { width: 11906, height: 16838 },
      margin: { top: 964, bottom: 964, left: 1134, right: 1134, header: 454, footer: 454 } } },
    headers: { default: header }, footers: { default: footer }, children: body }],
});
Packer.toBuffer(doc).then(b => { fs.writeFileSync(OUT, b); console.log('ok', OUT); });

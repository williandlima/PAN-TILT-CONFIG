const fs = require('fs');
const path = require('path');
const { imageSize } = (() => { try { return require('image-size'); } catch { return {}; } })();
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
const box = (title, text, fill) => new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [W], rows: [new TableRow({ children: [
  cell([new Paragraph({ children: [t(title, { bold: true })], spacing: { after: 40 } }),
        new Paragraph({ children: runs(text), alignment: AlignmentType.JUSTIFIED, spacing: { after: 0, line: 264 } })], W, { fill })] })] });

const body = [
  box('RESUMO RÁPIDO', 'No PAN-TILT CONFIG, escolher a COM do conversor (9600, 8-N-1, sem controle de fluxo) e clicar em **Iniciar comunicação**. No campo **Teclado**, digitar cada comando seguido de Enter: `RTS500`, `RPS500`, `RTS` e `RPS` (devem responder 500) e `DS` (confirmar com **Sim**). Desligar e religar a fonte e conferir de novo com `RTS` e `RPS`.', 'EDEDED'),
  spacer(),
  H1('1. OBJETIVO'),
  P('Este procedimento estabelece a sequência de atividades para configurar dois parâmetros do posicionador pan-tilt FLIR PTU-D300E pela interface RS-485, usando um notebook com Windows e o software PAN-TILT CONFIG (versão 0.3.0): a velocidade de reset do tilt (comando RTS) e a do pan (comando RPS), ambas em 500 posições por segundo. Ao final, os valores são gravados como padrão de inicialização da unidade (comando DS) e conferidos após desligar e religar a alimentação.'),
  P('A velocidade de reset é a velocidade com que cada eixo se move durante o ciclo de reset, em que o PTU percorre o curso até os limites para encontrar a sua referência de posição. O ciclo acontece ao energizar a unidade e ao receber o comando R.'),
  P('**IMPORTANTE:** o comando DS grava como padrão de inicialização **todos** os parâmetros em vigor, e não apenas RTS e RPS. Fazer a configuração com a unidade recém-energizada e sem alterar nenhum outro parâmetro na mesma sessão.'),
  P('Os comandos e as respostas deste procedimento são os do procedimento equivalente feito com o software Docklight, conferidos numa unidade com firmware v3.5.0. O PAN-TILT CONFIG envia os mesmos comandos ASCII, terminados em <CR><LF>.'),
  box('NOTA SOBRE AS FIGURAS', 'As telas do PAN-TILT CONFIG neste documento (Figuras 3 a 9) foram geradas com o programa real ligado a um PTU **emulado**, que repete as respostas registradas no procedimento com Docklight (eco, "*", "* Tilt reset speed is 500" e a mensagem de partida). Os horários e a porta mostrados nas telas são dessa geração. Substituir pelas capturas da primeira execução com o equipamento real.', 'FFF2CC'),
  spacer(),
  H1('2. EQUIPAMENTOS E MATERIAIS UTILIZADOS'),
  CAP('Tabela 1: Equipamentos e materiais utilizados'),
  table([900, 5638, 1300, 1800], ['ITEM', 'DESCRIÇÃO', 'QUANT.', 'CÓDIGO'], [
    ['1', 'Posicionador pan-tilt FLIR PTU-D300E, com o curso livre de obstáculos', '1', '—'],
    ['2', 'Fonte de alimentação CC Keysight, modelo N5766A', '1', '—'],
    ['3', 'Notebook com Windows 10/11 (64 bits) e o PAN-TILT CONFIG 0.3.0 (versão portátil, sem instalação)', '1', '—'],
    ['4', 'Conversor USB/RS-485 Black Box, modelo SP390A-R2, com o cabo até a porta host do PTU', '1', '—'],
  ], { center: [0, 2, 3] }),
  new Paragraph({ children: [new PageBreak()] }),
  H1('3. SETUP'),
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
  spacer(),
  NUM('**Segurança.** Com o PTU desligado, conferir que o curso completo dos dois eixos está livre de pessoas, cabos e obstáculos. Ao ser energizado, o PTU move os dois eixos até os limites de curso sem aviso.', 'setup'),
  NUM('**Ligação.** Com o PTU desligado, ligar o conversor SP390A-R2 à porta host do PTU conforme a Tabela 2 e o conversor a uma porta USB do notebook.', 'setup'),
  NUM('**Porta COM.** No Gerenciador de Dispositivos do Windows (tecla Windows + X), em "Portas (COM e LPT)", anotar a porta do conversor, que aparece como "USB Serial Port (COMx)". Na Figura 2, é a COM10.', 'setup'),
  CAP('Figura 2: Gerenciador de Dispositivos — conversor SP390A-R2 como USB Serial Port (COM10)'),
  IMG('f2_gerenciador.png', 4.6),
  NUM('**Alimentação.** Ajustar a fonte Keysight N5766A conforme o manual do PTU, habilitar a saída (OUTPUT ON) e aguardar os eixos pararem (fim do ciclo de reset).', 'setup'),
  NUM('**PAN-TILT CONFIG.** Na primeira vez, descompactar o arquivo PAN-TILT-CONFIG-0.3.0-portatil-win64.zip numa pasta do notebook e rodar **Autoteste.bat**: deve aparecer AUTOTESTE OK. Abrir o programa por **PAN-TILT CONFIG.bat** (Figura 3). Se o Windows exibir um aviso do SmartScreen, clicar em Mais informações → Executar assim mesmo.', 'setup'),
  CAP('Figura 3: PAN-TILT CONFIG — janela principal com projeto novo e comunicação parada'),
  IMG('f3_janela.png', 6.5),
  P('Na barra superior (Figura 4): **Porta** = a COM anotada (o botão de atualizar refaz a lista de portas); **Baud** = 9600. Dados 8, paridade nenhuma, 1 stop bit e controle de fluxo desligado são fixos no programa, indicados pelo texto "8-N-1 · sem fluxo". Não há tela de configuração a abrir.', { keepNext: true }),
  CAP('Figura 4: PAN-TILT CONFIG — barra superior: porta, 9600, 8-N-1 sem fluxo, Iniciar comunicação, Log em arquivo, GRAVAR NO PTU (DS) e PARAR'),
  IMG('f4_barra.png', 6.6),
  NUM('**Registro.** Clicar em **Log em arquivo**. Na janela que abre, trocar "SN" no nome sugerido pelo nº de série da unidade (PTU-D300E_<nº de série>_<data>_<hora>.txt) e clicar em Salvar. A pasta padrão é Documentos\\PAN-TILT CONFIG. A barra de status passa a mostrar "Log: <nome do arquivo>".', 'setup'),
  NUM('**Abrir a porta.** Clicar em **Iniciar comunicação**. O botão muda para "Parar comunicação", os botões GRAVAR NO PTU (DS) e PARAR ficam ativos e a barra de status mostra a porta e "9600 8N1" (Figura 5).', 'setup'),
  NUM('**Digitação.** Não é preciso ligar nenhum modo de teclado: os comandos são digitados no campo **Teclado**, embaixo da janela de comunicação.', 'setup'),
  CAP('Figura 5: PAN-TILT CONFIG — comunicação iniciada e log em arquivo ativo (barra de status)'),
  IMG('f5_iniciado.png', 6.5),
  P('**Como digitar os comandos:** clicar no campo Teclado, digitar o comando inteiro e pressionar Enter. O Enter envia o comando com <CR><LF>, e só então o PTU executa o comando e responde.', { keepNext: true }),
  BUL('O comando aparece em uma linha [TX] (enviado, em laranja) e em uma linha [RX] (eco do PTU, em azul), seguido da resposta em outra linha [RX]. Isso é normal.'),
  BUL('Resposta iniciada por "*": comando aceito. Iniciada por "!": erro (a linha aparece em vermelho).'),
  BUL('Maiúsculas e minúsculas são equivalentes: rts500 e RTS500 dão o mesmo resultado (Figura 6).'),
  BUL('Erro de digitação: corrigir no próprio campo antes do Enter (Backspace funciona, porque nada vai ao PTU antes do Enter). Se o comando errado já foi enviado, aguardar o "!" e digitar o comando inteiro de novo.'),
  BUL('As setas ↑ e ↓ no campo Teclado trazem de volta os comandos já digitados.'),
  H1('4. PROCEDIMENTO DE CONFIGURAÇÃO'),
  P('Executar os passos da Tabela 3 na ordem, um de cada vez, conferindo a resposta antes do próximo. Os detalhes de cada passo estão nas seções 4.1 a 4.5.'),
  CAP('Tabela 3: Sequência de configuração'),
  table([900, 2500, 5238, 1000], ['PASSO', 'DIGITAR + ENTER', 'RESPOSTA ESPERADA', 'OK?'], [
    ['1', 'RTS500', '*', ''], ['2', 'RPS500', '*', ''],
    ['3', 'RTS', '* Tilt reset speed is 500', ''], ['4', 'RPS', '* Pan reset speed is 500', ''],
    ['5', 'DS (confirmar Sim)', '*', ''],
    ['6', '(desligar e religar a fonte)', '### PAN-TILT CONTROLLER, versão do firmware e Initializing... terminado em *', ''],
    ['7', 'RTS', '* Tilt reset speed is 500', ''], ['8', 'RPS', '* Pan reset speed is 500', ''],
  ], { center: [0, 1], mono: [1, 2] }),
  H2('4.1 Programação (passos 1 e 2)'),
  NUM('Digitar `RTS500` e Enter. O PTU responde "*".', 'p41'),
  NUM('Digitar `RPS500` e Enter. O PTU responde "*".', 'p41'),
  H2('4.2 Conferência dos valores (passos 3 e 4)'),
  NUM('Digitar `RTS` e Enter. Resposta esperada: "* Tilt reset speed is 500" (Figura 6).', 'p42'),
  NUM('Digitar `RPS` e Enter. Resposta esperada: "* Pan reset speed is 500" (Figura 8).', 'p42'),
  P('Se algum valor for diferente de 500, repetir o passo de programação correspondente antes de seguir.'),
  CAP('Figura 6: Passos 1 a 3 — rts500, RPS500 e RTS, com as respostas do PTU (destacadas)'),
  IMG('f6_passos1a3_c.png', 6.5),
  H2('4.3 Gravação (passo 5)'),
  NUM('Só depois de conferir os dois valores, digitar `DS` e Enter (ou clicar no botão **GRAVAR NO PTU (DS)**). O programa pede confirmação (Figura 7): clicar em **Sim**. O PTU responde "*" (Figura 8). Sem o DS, os valores valem só até a unidade ser desligada.', 'p43'),
  NUM('Aguardar alguns segundos após a resposta antes de desligar, para a gravação terminar.', 'p43'),
  CAP('Figura 7: PAN-TILT CONFIG — confirmação antes de enviar o DS'),
  IMG('f7_confirma_ds.png', 3.6),
  CAP('Figura 8: Passos 4 e 5 — RPS ("Pan reset speed is 500") e DS ("*")'),
  IMG('f8_passos4e5_c.png', 6.5),
  H2('4.4 Desligar e religar a fonte (passo 6)'),
  NUM('Conferir que o curso está livre. Na fonte Keysight N5766A, desabilitar a saída (OUTPUT OFF), aguardar cerca de 10 s e habilitá-la de novo (OUTPUT ON). Não é preciso parar a comunicação no PAN-TILT CONFIG.', 'p44'),
  NUM('Ao energizar, o PTU envia alguns caracteres sem sentido (<NUL>, ?), o que é normal na partida, e depois a identificação (Figura 9):', 'p44'),
  CODE('### PAN-TILT CONTROLLER'),
  CODE('### v3.5.0, (C)2010-2017 FLIR Systems, Inc., All Rights Reserved'),
  CODE('Initializing...!T!T!P!P*'),
  spacer(),
  P('Anotar a versão do firmware na Tabela 4. Aguardar o "*" final e os eixos pararem (fim do ciclo de reset). O movimento já acontece na nova velocidade.'),
  H2('4.5 Conferência após religar (passos 7 e 8)'),
  NUM('Digitar `RTS` e Enter. Resposta esperada: "* Tilt reset speed is 500".', 'p45'),
  NUM('Digitar `RPS` e Enter. Resposta esperada: "* Pan reset speed is 500".', 'p45'),
  P('Os dois valores em 500 depois de religar confirmam que o DS gravou a configuração.'),
  CAP('Figura 9: Passos 6 a 8 — partida do PTU após religar a fonte (identificação e firmware v3.5.0), RTS e RPS com 500'),
  IMG('f9_partida_c.png', 6.5),
  H2('4.6 Encerramento'),
  NUM('Clicar em **Parar comunicação**.', 'p46'),
  NUM('Clicar de novo em **Log em arquivo** para fechar o registro (fechar o programa também fecha o arquivo). Guardar o arquivo de registro junto com a Tabela 4.', 'p46'),
  NUM('Desabilitar a saída da fonte, se for o caso, e desconectar o conversor.', 'p46'),
  CAP('Tabela 4: Registro da configuração'),
  table([3000, 1600, 1700, 1800, 1538], ['PARÂMETRO', 'PROGRAMADO', 'CONFERIDO', 'APÓS RELIGAR', 'OK?'], [
    ['Velocidade de reset do tilt (RTS)', '500', '', '', ''],
    ['Velocidade de reset do pan (RPS)', '500', '', '', ''],
    ['Gravação (DS)', '—', 'Resposta "*"', '—', ''],
    ['Versão do firmware (partida)', '—', '—', '', ''],
  ], { center: [1, 2, 3, 4] }),
  spacer(),
  P('Nº de série do PTU: ____________________   Executado por: ____________________   Data: ____/____/______', { align: AlignmentType.LEFT }),
  H1('5. RESOLUÇÃO DE PROBLEMAS'),
  CAP('Tabela 5: Resolução de problemas'),
  table([3000, 6638], ['SINTOMA', 'CAUSA PROVÁVEL E AÇÃO'], [
    ['A porta COM não aparece na lista do PAN-TILT CONFIG', 'Driver do conversor não instalado ou conversor desconectado. Reconectar, conferir no Gerenciador de Dispositivos e clicar no botão de atualizar a lista de portas.'],
    ['Mensagem "Não foi possível iniciar" ao clicar em Iniciar comunicação', 'Porta COM errada ou em uso por outro programa (por exemplo, o Docklight). Fechar o outro programa e tentar de novo.'],
    ['Mensagem "Clique em Iniciar comunicação primeiro" ao teclar Enter', 'A comunicação está parada. Clicar em Iniciar comunicação.'],
    ['O comando aparece em [TX], mas não há eco em [RX] nem resposta', 'Verificar, nesta ordem: PTU energizado; porta COM correta; Baud 9600; inverter os fios A e B; ligação do GND.'],
    ['Caracteres ilegíveis na resposta', 'Taxa diferente da configurada no PTU. Clicar em Parar comunicação, testar 19200, 38400, 57600 e 115200 no campo Baud e iniciar de novo.'],
    ['Resposta "!" (linha em vermelho)', 'Erro de digitação ou valor fora da faixa. Digitar o comando inteiro de novo. Se persistir no RTS500/RPS500, conferir o limite de velocidade da unidade no manual.'],
    ['Caracteres <NUL>, ? e outros ao religar a fonte', 'Normal na partida do PTU. Aguardar a identificação e o "*" de Initializing... (Figura 9).'],
    ['Valores voltam ao anterior depois de religar', 'O DS não foi enviado (confirmação respondida com Não), não foi aceito ou a fonte foi desligada logo depois. Repetir os passos 1 a 5 e aguardar alguns segundos antes de desligar.'],
    ['Outros parâmetros mudaram após o DS', 'Algum parâmetro foi alterado na mesma sessão antes do DS e também foi gravado. Restaurar o valor correto e enviar DS de novo.'],
    ['Botões GRAVAR NO PTU (DS) e PARAR em cinza', 'A comunicação está parada. Clicar em Iniciar comunicação.'],
    ['Autoteste.bat não mostra AUTOTESTE OK', 'Pasta descompactada incompleta ou aberta de dentro do .zip. Descompactar de novo numa pasta local e repetir.'],
  ]),
];

const numbering = { config: [
  { reference: 'bul', levels: [{ level: 0, format: LevelFormat.BULLET, text: '●', alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 720, hanging: 360 } }, run: { font: FONT, size: 16 } } }] },
  ...['setup', 'p41', 'p42', 'p43', 'p44', 'p45', 'p46'].map(r => ({ reference: r, levels: [{ level: 0,
      format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 540, hanging: 360 } }, run: { font: FONT, bold: true } } }] })),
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

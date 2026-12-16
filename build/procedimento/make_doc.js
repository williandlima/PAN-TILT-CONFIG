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
const TITLE = 'TÍTULO: PROCEDIMENTO DE CONFIGURAÇÃO E TESTE DA VELOCIDADE DE RESET (RPS/RTS) DO PAN-TILT FLIR PTU-D300E COM O PAN-TILT CONFIG';
const hw = [4400, 1746, 1746, 1746];
const header = new Header({ children: [new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: hw, rows: [
  new TableRow({ children: [cell('', hw[0], { rowSpan: 3 }), cell(TITLE, hw[1] * 3, { span: 3, bold: true, size: 18 })] }),
  new TableRow({ children: [cell('TIPO: PTC', hw[1], { size: 18 }), cell('REVISÃO: 02', hw[2]), cell('FOLHA:', hw[3])] }),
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

const ENG = s => new Paragraph({ children: runs(s), numbering: { reference: 'eng', level: 0 },
  alignment: AlignmentType.LEFT, spacing: { before: 60, after: 40, line: 264 }, keepNext: true });

const body = [
  H1('1. OBJETIVO'),
  P('Configurar e testar a velocidade de reset do tilt (RTS) e do pan (RPS) do pan-tilt FLIR PTU-D300E em 500 posições/s pela RS-485, com o PAN-TILT CONFIG 0.5.2 no modo **PRODUÇÃO**: o programa executa o procedimento sozinho, grava os valores com DS, confere após religar a alimentação e emite a folha de resultados (APROVADO ou REPROVADO) em PDF.'),
  box('ATENÇÃO', [
    '**Movimento sem aviso:** ao ser energizado ou resetado, o PTU leva os dois eixos até os limites de curso. Manter o curso livre de pessoas, cabos e obstáculos durante todo o procedimento.',
    '**DS grava tudo:** o DS grava como padrão **todos** os parâmetros em vigor, não só RTS e RPS. Não alterar nenhum outro parâmetro antes do procedimento.',
    '**Durante o procedimento:** não fechar o programa, não desconectar o cabo USB e só mexer na fonte quando o programa pedir.',
  ], 'FDE9D9'),
  spacer(),
  box('NOTA SOBRE AS FIGURAS', 'As telas do PAN-TILT CONFIG (Figuras 3 a 11) foram geradas com o programa real ligado a um PTU **emulado**, que repete as respostas registradas no procedimento com Docklight (firmware v3.5.0). A resposta ao comando V, os valores da configuração encontrada no início, o nº de série, o operador, o IF, os horários e a porta são **exemplos** dessa geração. Substituir pelas capturas da primeira execução no equipamento real.', 'FFF2CC'),
  spacer(),
  H1('2. EQUIPAMENTOS E MATERIAIS'),
  CAP('Tabela 1: Equipamentos e materiais'),
  table([900, 5638, 1300, 1800], ['ITEM', 'DESCRIÇÃO', 'QUANT.', 'CÓDIGO'], [
    ['1', 'Posicionador pan-tilt FLIR PTU-D300E', '1', '—'],
    ['2', 'Fonte de alimentação CC Keysight N5766A', '1', '—'],
    ['3', 'Notebook Windows 10/11 64 bits com o PAN-TILT CONFIG 0.5.2 (versão portátil)', '1', '—'],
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

  H1('3. PREPARAÇÃO'),
  STEP('**Desligar** a saída da fonte (OUTPUT OFF).'),
  STEP('**Conferir** que o curso completo dos dois eixos está livre.'),
  STEP('**Ligar** o conversor SP390A-R2 à porta host do PTU conforme a Tabela 2.'),
  STEP('**Conectar** o conversor a uma porta USB do notebook.'),
  STEP('**Abrir** o Gerenciador de Dispositivos (tecla Windows + X → Gerenciador de Dispositivos).'),
  STEP('**Expandir** "Portas (COM e LPT)" e **anotar** a porta "USB Serial Port (COMx)".'),
  VER('o conversor aparece como USB Serial Port (Figura 2).'),
  CAP('Figura 2: Gerenciador de Dispositivos — conversor como USB Serial Port (COM10)'),
  IMG('f2_gerenciador.png', 4.4),
  STEP('**Ajustar** a fonte conforme o manual do PTU e **ligar** a saída (OUTPUT ON).'),
  STEP('**Aguardar** os eixos pararem (fim do ciclo de reset).'),
  STEP('Somente na primeira vez: **descompactar** o PAN-TILT CONFIG numa pasta local e **executar** Autoteste.bat.'),
  VER('a janela mostra "AUTOTESTE OK".'),
  STEP('**Abrir** o programa por **PAN-TILT CONFIG.bat**.'),
  STEP('Na barra superior, **clicar** em **PRODUÇÃO**.'),
  VER('o botão PRODUÇÃO fica laranja e o painel "PROCEDIMENTO DE CONFIGURAÇÃO E TESTE" aparece à esquerda (Figura 3).'),
  CAP('Figura 3: PAN-TILT CONFIG no modo PRODUÇÃO, comunicação parada'),
  IMG('f3_janela.png', 6.6),
  STEP('**Selecionar** em **Porta** a COM anotada no passo 6.'),
  STEP('**Selecionar** **Baud** = 9600.'),
  VER('a barra mostra "8-N-1 · sem fluxo" (Figura 4).'),
  CAP('Figura 4: Barra superior — modo, Porta, Baud, Iniciar comunicação, Log em arquivo, GRAVAR NO PTU (DS), PARAR'),
  IMG('f4_barra.png', 6.6),
  OBS('para guardar também toda a comunicação em texto, **clicar** em **Log em arquivo** e **salvar** (opcional; a folha de resultados já registra o procedimento).'),

  H1('4. DADOS DO PAN-TILT E DO RESPONSÁVEL'),
  STEP('Em **DADOS DO PAN-TILT**, **conferir** o **Modelo / PN** (vem preenchido com PTU-D300E; corrigir se for outro PN).'),
  STEP('**Digitar** o **Nº de série** do PTU, conforme a etiqueta.'),
  OBS('campo obrigatório: sem ele o procedimento não inicia.'),
  STEP('Em **RESPONSÁVEL (OPCIONAL)**, **digitar** o **Operador** e o **IF**, se for o caso.'),
  VER('os campos preenchidos (Figura 5). Data e hora não são digitadas: entram sozinhas na folha de resultados.'),
  CAP('Figura 5: Dados do pan-tilt, responsável e painel do procedimento'),
  IMG('f5_dados.png', 3.0),

  H1('5. EXECUÇÃO AUTOMÁTICA'),
  STEP('**Clicar** em **▶ Iniciar procedimento**.'),
  OBS('se a comunicação estiver parada, o programa a inicia nesse momento.'),
  STEP('Na janela de confirmação (Figura 6), **clicar** em **Sim**.'),
  CAP('Figura 6: Confirmação antes de iniciar o procedimento'),
  IMG('f6_confirma.png', 4.2),
  STEP('**Aguardar**, sem clicar em nada. O programa lê o firmware (V) e a configuração atual (12 parâmetros), programa `RTS500` e `RPS500`, confere com `RTS` e `RPS` e grava com `DS`.'),
  VER('a coluna **Resultado** da tabela passa a **OK** em cada etapa e cada comando aparece em [TX] (laranja) com a resposta em [RX] (azul) na área de comunicação.'),
  STEP('Quando aparecer o **aviso laranja** (Figura 7), **aguardar** alguns segundos e **desligar** a saída da fonte (OUTPUT OFF).'),
  STEP('**Aguardar** cerca de 10 s e **ligar** a saída da fonte (OUTPUT ON). Não clicar em nada no programa.'),
  OBS('o programa espera a mensagem de partida do PTU por até 3 minutos.'),
  CAP('Figura 7: Aviso para religar a fonte, depois do DS aceito'),
  IMG('f7_religar.png', 6.6),
  STEP('**Aguardar** a mensagem de partida e as duas conferências finais (RTS e RPS).'),
  VER('o resultado **APROVADO** em verde abaixo da tabela (Figura 8). A folha de resultados abre sozinha.'),
  CAP('Figura 8: Procedimento concluído — APROVADO'),
  IMG('f8_aprovado.png', 6.6),

  H1('6. FOLHA DE RESULTADOS'),
  STEP('Na folha de resultados (Figura 9), **conferir**: resultado APROVADO, Nº de série, data, hora e firmware.'),
  STEP('**Clicar** em **Salvar PDF…**, **escolher** a pasta e **clicar** em **Salvar**.'),
  OBS('o nome já vem pronto: `PTU-D300E_<nº de série>_<AAAAMMDD-HHMM>_configuracao-teste.pdf`.'),
  STEP('**Clicar** em **Fechar**.'),
  OBS('a folha pode ser aberta de novo por **Ver folha de resultados** ou Ctrl+R, até iniciar outro procedimento.'),
  CAP('Figura 9: Folha de resultados — APROVADO'),
  IMG('f9_folha.png', 4.4),

  H1('7. SE O RESULTADO FOR REPROVADO OU INTERROMPIDO'),
  STEP('Na folha, **ler** em **FALHAS E AVISOS DETECTADOS** qual etapa falhou e o valor obtido (Figura 10).'),
  STEP('**Salvar** o PDF da folha, como registro da tentativa.'),
  STEP('**Corrigir** a causa conforme a Tabela 3 e **repetir** a partir do passo 17.'),
  CAP('Figura 10: Folha de resultados — REPROVADO (DS não gravou: após religar, RTS voltou a 1000)'),
  IMG('f10_reprovado.png', 5.2),

  H1('8. ENCERRAMENTO'),
  STEP('**Clicar** em **Parar comunicação**.'),
  STEP('Se o log foi ligado, **clicar** em **Log em arquivo** para fechar o registro.'),
  STEP('**Desligar** a saída da fonte, se for o caso, e **desconectar** o conversor.'),
  STEP('**Arquivar** o PDF da folha de resultados (e o log, se houver).'),

  H1('9. ALTERNATIVA MANUAL — MODO ENGENHARIA'),
  P('Usar só para diagnóstico ou quando o modo PRODUÇÃO não puder ser usado. Os passos E1 a E8 substituem os passos 17 a 25.'),
  ENG('Na barra superior, **clicar** em **ENGENHARIA** e depois em **Iniciar comunicação**.'),
  VER('a barra de status mostra a versão do firmware e "configuração atual lida" (Figura 11).'),
  ENG('**Pressionar F1** (`RTS500`) e **F2** (`RPS500`).'),
  VER('resposta "*" para cada um.'),
  ENG('**Pressionar F3** (`RTS`) e **F4** (`RPS`).'),
  VER('respostas "* Tilt reset speed is 500" e "* Pan reset speed is 500".'),
  ENG('**Pressionar F5** (`DS`) e **clicar** em **Sim** na confirmação.'),
  VER('resposta "*".'),
  ENG('**Aguardar** alguns segundos, **desligar** a fonte, **aguardar** cerca de 10 s e **ligar** de novo.'),
  VER('a mensagem de partida termina em "Initializing...!T!T!P!P*".'),
  ENG('**Pressionar F3** e **F4**.'),
  VER('as duas respostas com 500. Se não, o DS não gravou: repetir a partir do E2.'),
  ENG('**Clicar** em **Folha de engenharia** e depois em **Salvar PDF…**.'),
  ENG('**Seguir** com o encerramento (seção 8).'),
  CAP('Figura 11: Modo ENGENHARIA — sequências F1 a F5 do procedimento e leitura inicial do PTU'),
  IMG('f11_engenharia.png', 6.6),

  H1('10. RESOLUÇÃO DE PROBLEMAS'),
  CAP('Tabela 3: Resolução de problemas'),
  table([3300, 6338], ['SINTOMA', 'AÇÃO'], [
    ['A COM não aparece na lista', 'Reconectar o conversor. Conferir no Gerenciador de Dispositivos. Clicar no botão de atualizar a lista, ao lado de Porta.'],
    ['"Preencha o Nº de série…" ao iniciar', 'Digitar o Nº de série em DADOS DO PAN-TILT e clicar de novo em ▶ Iniciar procedimento.'],
    ['"Não foi possível iniciar"', 'Fechar outro programa que use a porta (por exemplo, o Docklight). Conferir a COM. Tentar de novo.'],
    ['INTERROMPIDO, "sem resposta em 5 s", logo na etapa 1', 'Verificar, nesta ordem: PTU energizado; COM correta; Baud 9600; GND ligado. Inverter os fios A e B. Repetir do passo 17.'],
    ['Etapa 1 (versão do firmware) com AVISO', 'Nenhuma: o procedimento continua e a versão é confirmada pela mensagem de partida, no religar.'],
    ['FALHA em "Programar vel. reset" (resposta "!")', 'Conferir no manual o limite de velocidade de reset. Repetir do passo 17.'],
    ['FALHA em "Religar a alimentação" (a mensagem de partida não chegou)', 'Conferir que a fonte foi desligada e religada depois do aviso laranja. Repetir do passo 17.'],
    ['FALHA em "Conferir … após religar" (valor diferente de 500)', 'O DS não gravou. Repetir do passo 17, aguardando alguns segundos depois do aviso antes de desligar a fonte.'],
    ['INTERROMPIDO, "comunicação perdida"', 'Reconectar o cabo USB, selecionar a COM de novo e repetir do passo 17.'],
    ['Outros parâmetros mudaram após o DS', 'Comparar com a tabela "Configuração encontrada no início" da folha. Restaurar o valor no modo ENGENHARIA e enviar DS.'],
    ['"Não foi possível gravar" ao salvar o PDF', 'Fechar o PDF se estiver aberto no leitor, ou escolher outra pasta, e clicar de novo em Salvar PDF….'],
    ['Autoteste.bat sem AUTOTESTE OK', 'Descompactar de novo numa pasta local (não executar de dentro do .zip) e repetir. Na versão em partes: extrair todas as partes no mesmo destino.'],
  ]),
];

const numbering = { config: [
  { reference: 'bul', levels: [{ level: 0, format: LevelFormat.BULLET, text: '●', alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 720, hanging: 360 } }, run: { font: FONT, size: 16 } } }] },
  { reference: 'passo', levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 540, hanging: 540 } }, run: { font: FONT, bold: true } } }] },
  { reference: 'eng', levels: [{ level: 0, format: LevelFormat.DECIMAL, text: 'E%1.', alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 540, hanging: 540 } }, run: { font: FONT, bold: true } } }] },
] };

const doc = new Document({
  title: 'Procedimento de configuração e teste da velocidade de reset (RTS/RPS) do PTU-D300E com o PAN-TILT CONFIG',
  creator: 'PAN-TILT CONFIG',
  styles: { default: { document: { run: { font: FONT, size: 21 } } } },
  numbering,
  sections: [{ properties: { page: { size: { width: 11906, height: 16838 },
      margin: { top: 964, bottom: 964, left: 1134, right: 1134, header: 454, footer: 454 } } },
    headers: { default: header }, footers: { default: footer }, children: body }],
});
Packer.toBuffer(doc).then(b => { fs.writeFileSync(OUT, b); console.log('ok', OUT); });

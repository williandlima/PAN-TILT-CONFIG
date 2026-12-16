const fs = require('fs');
const path = require('path');
const D = require('docx');
const { Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, AlignmentType,
  ImageRun, Header, Footer, PageNumber, BorderStyle, ShadingType, LevelFormat, VerticalAlign, PageBreak, HeadingLevel } = D;

const S = process.argv[2];             // pasta das telas
const OUT = process.argv[3];
const VERSAO = process.argv[4] || '0.7.2';
const ANO = String(new Date().getFullYear());

// ---------------------------------------------------------------- formatação ABNT
// NBR 14724: A4; margens superior e esquerda 3 cm, inferior e direita 2 cm;
// fonte 12 no texto e 10 nas legendas e fontes das ilustrações e tabelas;
// entrelinha 1,5 no texto e simples nas legendas, fontes e notas.
// NBR 6024: seções numeradas sem ponto após o número; primária em MAIÚSCULAS e negrito.
// Ilustrações (5.8): identificação em cima ("Figura N – título"), fonte embaixo.
// Tabelas (IBGE): identificação em cima, fonte embaixo, sem bordas laterais.
// Quadros (texto): identificação em cima, fonte embaixo, todas as bordas.
const FONT = 'Arial';
const PT = 24, PT_SM = 20;             // 12 pt e 10 pt (meios-pontos)
const L15 = 360, L1 = 240;             // entrelinha 1,5 e simples
const CM = 567;
const W = 11906 - 3 * CM - 2 * CM;     // largura útil: 21 cm − 3 cm − 2 cm (DXA)
const bd = { style: BorderStyle.SINGLE, size: 4, color: '000000' };
const nb = { style: BorderStyle.NONE, size: 0, color: 'FFFFFF' };
const borders = { top: bd, bottom: bd, left: bd, right: bd };

function pngSize(file) {
  const b = fs.readFileSync(file);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
}
const t = (text, o = {}) => new TextRun({ text, font: FONT, size: o.size || PT, bold: o.bold, italics: o.italics, color: o.color });
const mono = (text, o = {}) => new TextRun({ text, font: 'Courier New', size: o.size || PT - 2, bold: o.bold });
function runs(s, size) {     // **negrito** e `mono`
  const out = [];
  s.split(/(\*\*[^*]+\*\*|`[^`]+`)/).forEach(p => {
    if (!p) return;
    if (p.startsWith('**')) out.push(t(p.slice(2, -2), { bold: true, size }));
    else if (p.startsWith('`')) out.push(mono(p.slice(1, -1), { bold: true, size: size ? size - 2 : undefined }));
    else out.push(t(p, { size }));
  });
  return out;
}
// parágrafo de texto: justificado, recuo de 1,25 cm na primeira linha, entrelinha 1,5
const P = (s, o = {}) => new Paragraph({ children: runs(s), alignment: AlignmentType.JUSTIFIED,
  indent: { firstLine: o.noIndent ? 0 : 709 }, spacing: { after: 0, line: L15 }, keepNext: o.keepNext });
const H1 = s => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [t(s, { bold: true })],
  spacing: { before: L15, after: L15, line: L15 }, keepNext: true });
const spacer = () => new Paragraph({ children: [], spacing: { after: 0, line: L15 } });

// numeração de passos, figuras e tabelas na ordem do texto (referências sempre certas)
const STEPNO = {}; let nStep = 0;
const FIG_ORDER = ['setup', 'gerenciador', 'janela', 'barra', 'dados', 'confirma', 'reset', 'aprovado', 'folha', 'reprovado'];
const fig = k => { const i = FIG_ORDER.indexOf(k); if (i < 0) throw new Error('figura ' + k); return 'Figura ' + (i + 1); };
const QUADROS = ['siglas', 'equip', 'ligacao', 'problemas'];
const quadro = k => 'Quadro ' + (QUADROS.indexOf(k) + 1);
const TABELAS = ['verif'];
const tabela = k => 'Tabela ' + (TABELAS.indexOf(k) + 1);
const passo = k => { if (!(k in STEPNO)) throw new Error('passo ' + k + ' ainda não definido'); return 'passo ' + STEPNO[k]; };

// identificação (em cima) e fonte (embaixo): 10 pt, entrelinha simples
const IDENT = s => new Paragraph({ children: [t(s, { size: PT_SM, bold: true })], alignment: AlignmentType.CENTER,
  spacing: { before: 240, after: 60, line: L1 }, keepNext: true, keepLines: true });
const FONTE = s => new Paragraph({ children: [t('Fonte: ', { size: PT_SM, bold: true }), t(s, { size: PT_SM })],
  alignment: AlignmentType.CENTER, spacing: { before: 60, after: 240, line: L1 } });
const FONTE_TELA = 'captura de tela do PAN-TILT CONFIG ' + VERSAO + ', com PTU emulado (' + ANO + ').';
const FONTE_AUTOR = 'elaborado pelo autor (' + ANO + ').';

function FIG(key, titulo, file, widthIn, fonte = FONTE_TELA) {
  const { w, h } = pngSize(path.join(S, file));
  const px = Math.round(widthIn * 96);
  return [IDENT(fig(key) + ' – ' + titulo),
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { after: 0 },
      children: [new ImageRun({ type: 'png', data: fs.readFileSync(path.join(S, file)),
        transformation: { width: px, height: Math.round(px * h / w) } })] }),
    FONTE(fonte)];
}
function cell(content, width, o = {}) {
  const size = o.size || PT_SM;
  const paras = (Array.isArray(content) ? content : [content]).map(c => typeof c === 'string'
    ? new Paragraph({ children: o.mono ? [mono(c, { size: size - 2 })] : (o.bold ? [t(c, { bold: true, size })] : runs(c, size)),
        alignment: o.align || AlignmentType.LEFT, spacing: { after: 0, line: L1 } }) : c);
  return new TableCell({ children: paras, width: { size: width, type: WidthType.DXA }, borders: o.borders || borders,
    verticalAlign: o.v || VerticalAlign.CENTER, columnSpan: o.span, rowSpan: o.rowSpan,
    shading: o.fill ? { fill: o.fill, type: ShadingType.CLEAR, color: 'auto' } : undefined,
    margins: { top: 40, bottom: 40, left: 90, right: 90 } });
}
// Quadro: texto, todas as bordas
function QUADRO(key, titulo, widths, head, rows, o = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  return [IDENT(quadro(key) + ' – ' + titulo), new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    alignment: AlignmentType.CENTER,
    rows: [new TableRow({ tableHeader: true, cantSplit: true, children: head.map((h, i) => cell(h, widths[i], { bold: true, fill: 'D9D9D9', align: AlignmentType.CENTER })) }),
      ...rows.map(r => new TableRow({ cantSplit: true, children: r.map((c, i) => cell(c, widths[i],
        { align: (o.center || []).includes(i) ? AlignmentType.CENTER : AlignmentType.LEFT, mono: (o.mono || []).includes(i) })) }))] }),
    FONTE(o.fonte || FONTE_AUTOR)];
}
// Tabela (IBGE): traço em cima, embaixo do cabeçalho e no fim; sem bordas laterais nem verticais
function TABELA(key, titulo, widths, head, rows, o = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  const last = rows.length - 1;
  const b = (top, bottom) => ({ top: top ? bd : nb, bottom: bottom ? bd : nb, left: nb, right: nb });
  return [IDENT(tabela(key) + ' – ' + titulo), new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    alignment: AlignmentType.CENTER,
    rows: [new TableRow({ tableHeader: true, cantSplit: true, children: head.map((h, i) => cell(h, widths[i], { bold: true, align: AlignmentType.CENTER, borders: b(true, true) })) }),
      ...rows.map((r, j) => new TableRow({ cantSplit: true, children: r.map((c, i) => cell(c, widths[i],
        { align: (o.center || []).includes(i) ? AlignmentType.CENTER : AlignmentType.LEFT, borders: b(false, j === last) })) }))] }),
    FONTE(o.fonte || FONTE_AUTOR)];
}

// ---------------------------------------------------------------- cabeçalho / rodapé (formulário da empresa)
const TITLE = 'TÍTULO: PROCEDIMENTO DE CONFIGURAÇÃO E TESTE DO PAN-TILT FLIR PTU-D300E COM O PAN-TILT CONFIG';
const hw = [Math.round(W * 0.46), 0, 0, 0]; hw[1] = hw[2] = Math.floor((W - hw[0]) / 3); hw[3] = W - hw[0] - hw[1] * 2;
const header = new Header({ children: [new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: hw, rows: [
  new TableRow({ children: [cell('', hw[0], { rowSpan: 3 }), cell(TITLE, hw[1] * 2 + hw[3], { span: 3, bold: true, size: 16 })] }),
  new TableRow({ children: [cell('TIPO: PTC', hw[1], { size: 16 }), cell('REVISÃO: 07', hw[2], { size: 16 }), cell('FOLHA:', hw[3], { size: 16 })] }),
  new TableRow({ children: [cell('CÓDIGO:', hw[1] + hw[2], { span: 2, size: 16 }), cell('PN:', hw[3], { size: 16 })] }),
] }), new Paragraph({ children: [], spacing: { after: 120 } })] });
const fw = [Math.round(W * 0.24), Math.round(W * 0.24), Math.round(W * 0.32), 0]; fw[3] = W - fw[0] - fw[1] - fw[2];
const pag = new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0 }, children: [
  t('PÁGINA', { bold: true, size: 16 }), new TextRun({ break: 1 }),
  new TextRun({ children: [PageNumber.CURRENT, ' / ', PageNumber.TOTAL_PAGES], font: FONT, size: PT_SM })] });
const fcell = (title, line2, width) => cell([new Paragraph({ children: [t(title, { bold: true, size: 16 })] }),
  new Paragraph({ spacing: { before: 160 }, children: [t(line2, { size: 16 })] })], width, { v: VerticalAlign.TOP });
const footer = new Footer({ children: [new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: fw, rows: [
  new TableRow({ children: [fcell('FEITO POR', 'DATA:', fw[0]), fcell('APROVADO POR', 'DATA:', fw[1]),
    fcell('PROJETO/CONTRATO', 'Pan-tilt FLIR PTU-D300E — Avibras Aeroco', fw[2]), cell([pag], fw[3])] })] })] });

// ---------------------------------------------------------------- conteúdo
// Redação voltada à execução: um passo por ação, verbo no infinitivo no início,
// numeração contínua e, logo abaixo do passo, o que conferir antes de seguir.
const box = (title, text, fill) => new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [W], rows: [new TableRow({ cantSplit: true, children: [
  cell([new Paragraph({ children: [t(title, { bold: true, size: PT_SM + 2 })], spacing: { after: 40 } }),
        ...[].concat(text).map((x, i, a) => new Paragraph({ children: [...(a.length > 1 ? [t(String.fromCharCode(97 + i) + ') ', { size: PT_SM + 2 })] : []), ...runs(x, PT_SM + 2)],
          alignment: AlignmentType.JUSTIFIED, spacing: { after: 40, line: L1 } }))], W, { fill })] })] });
function STEP(s, key) {
  nStep += 1; if (key) STEPNO[key] = nStep;
  return new Paragraph({ children: runs(s), numbering: { reference: 'passo', level: 0 },
    alignment: AlignmentType.JUSTIFIED, spacing: { before: 60, after: 0, line: L15 }, keepNext: true });
}
const VER = s => new Paragraph({ children: [t('Verificar: ', { bold: true, color: '1F4E79' }), ...runs(s)],
  alignment: AlignmentType.JUSTIFIED, indent: { left: 567 }, spacing: { after: 60, line: L15 } });
const NOTA = s => new Paragraph({ children: [t('Nota – ', { bold: true, size: PT_SM }), ...runs(s, PT_SM)],
  alignment: AlignmentType.JUSTIFIED, indent: { left: 567 }, spacing: { before: 40, after: 80, line: L1 } });

const body = [
  H1('1 OBJETIVO'),
  P('Este Procedimento de Configuração e Teste (PTC) aplica a configuração de produção ao pan-tilt FLIR PTU-D300E e o testa pela RS-485 com o PAN-TILT CONFIG ' + VERSAO + ' no modo **PRODUÇÃO**. O programa executa tudo sozinho: aplica `DF`, `DS`, `RPS500`, `RTS500`, `DS` e `R`; move o pan e depois o tilt a +20° e −20°; faz um novo reset; confere a resolução (42.631579 segundos de arco por contagem), os limites de curso (PN −14186, PX 14186, TN −7599, TX 2533) e a velocidade de reset (500); e emite a folha de resultados (APROVADO ou REPROVADO), que pode ser salva em PDF.'),
  P('O modo **ENGENHARIA** (comandos manuais, protegido por senha) não faz parte deste procedimento.'),
  spacer(),
  box('ATENÇÃO', [
    '**Movimento sem aviso:** ao ser energizado e nos dois resets (R), o PTU leva os dois eixos até os limites de curso; no teste, cada eixo vai a +20° e −20°. Manter o curso livre de pessoas, cabos e obstáculos durante todo o procedimento.',
    '**DF apaga a configuração:** o procedimento restaura a configuração de fábrica (DF) e grava a de produção (DS). A configuração encontrada no início fica registrada na folha de resultados.',
    '**Durante o procedimento:** não fechar o programa, não desconectar o cabo USB e não desligar a fonte.',
  ], 'FDE9D9'),
  spacer(),
  box('NOTA SOBRE AS FIGURAS', 'As telas do PAN-TILT CONFIG (' + fig('janela') + ' a ' + fig('reprovado') + ') foram geradas com o programa ligado a um PTU **emulado**. As respostas do PTU, o número de série, o operador, o IF, os horários e a porta são **exemplos**. Substituir pelas capturas da primeira execução no equipamento real.', 'FFF2CC'),

  H1('2 DOCUMENTOS DE REFERÊNCIA'),
  P('a) manual do usuário do posicionador FLIR PTU-D300E (fabricante);', { noIndent: true }),
  P('b) procedimento de configuração e reset do PTU-D300E (documento anterior a este PTC, com comandos digitados manualmente);', { noIndent: true }),
  P('c) ABNT NBR 14724 e ABNT NBR 6024, usadas na apresentação deste documento.', { noIndent: true }),

  H1('3 TERMOS E SIGLAS'),
  ...QUADRO('siglas', 'Termos e siglas usados neste procedimento', [1800, W - 1800], ['TERMO', 'SIGNIFICADO'], [
    ['PTU', 'Pan-Tilt Unit: o posicionador FLIR PTU-D300E.'],
    ['DF', 'Comando que restaura a configuração de fábrica do PTU.'],
    ['DS', 'Comando que grava a configuração atual na memória do PTU (mantida ao desligar).'],
    ['R', 'Comando de reset: os eixos vão aos limites de curso e voltam.'],
    ['RPS / RTS', 'Velocidade de reset do pan / do tilt.'],
    ['PN, PX / TN, TX', 'Limites mínimo e máximo de curso do pan / do tilt, em contagens.'],
    ['PR / TR', 'Resolução do pan / do tilt, em segundos de arco por contagem.'],
    ['COM', 'Porta serial do Windows criada pelo conversor USB/RS-485.'],
    ['IF', 'Identificação funcional do operador (opcional).'],
  ]),

  H1('4 EQUIPAMENTOS E MATERIAIS'),
  ...QUADRO('equip', 'Equipamentos e materiais', [800, W - 800 - 1100 - 1500, 1100, 1500], ['ITEM', 'DESCRIÇÃO', 'QUANT.', 'CÓDIGO'], [
    ['1', 'Posicionador pan-tilt FLIR PTU-D300E', '1', '—'],
    ['2', 'Fonte de alimentação CC Keysight N5766A', '1', '—'],
    ['3', 'Notebook Windows 10/11 64 bits com o PAN-TILT CONFIG ' + VERSAO + ' instalado (seção 5)', '1', '—'],
    ['4', 'Conversor USB/RS-485 Black Box SP390A-R2, com cabo até a porta host do PTU', '1', '—'],
  ], { center: [0, 2, 3] }),
  IDENT(fig('setup') + ' – Diagrama em blocos da montagem'),
  new Table({ width: { size: W, type: WidthType.DXA }, alignment: AlignmentType.CENTER,
    columnWidths: [1650, 700, 1650, 900, 1400, 450, W - 6750], rows: [new TableRow({ cantSplit: true, children: [
    cell('Notebook Windows (PAN-TILT CONFIG)', 1650, { align: AlignmentType.CENTER }),
    cell('→ USB →', 700, { align: AlignmentType.CENTER, borders: { top: nb, bottom: nb, left: nb, right: nb } }),
    cell('Conversor Black Box SP390A-R2', 1650, { align: AlignmentType.CENTER }),
    cell('→ A, B, GND →', 900, { align: AlignmentType.CENTER, borders: { top: nb, bottom: nb, left: nb, right: nb } }),
    cell('Cabo de par trançado', 1400, { align: AlignmentType.CENTER }),
    cell('→', 450, { align: AlignmentType.CENTER, borders: { top: nb, bottom: nb, left: nb, right: nb } }),
    cell('PTU-D300E (porta host) + fonte Keysight N5766A', W - 6750, { align: AlignmentType.CENTER }),
  ] })] }),
  FONTE(FONTE_AUTOR),
  ...QUADRO('ligacao', 'Ligação do conversor à porta host RS-485 do PTU (preencher com a pinagem do manual)', [Math.round(W / 3), Math.round(W / 3), W - 2 * Math.round(W / 3)],
    ['SINAL', 'CONVERSOR SP390A-R2 (TERMINAL)', 'PTU-D300E (CONECTOR HOST – PINO)'], [
    ['Dados + (B / D+)', '', ''], ['Dados − (A / D−)', '', ''], ['Terra de referência (GND)', '', '']]),

  H1('5 INSTALAÇÃO DO PROGRAMA (SOMENTE NA PRIMEIRA VEZ)'),
  P('Executar esta seção uma vez em cada notebook. Exige permissão de administrador do Windows. Se o PAN-TILT CONFIG ' + VERSAO + ' já estiver instalado, ir para a seção 6.'),
  STEP('**Baixar** as partes `PAN-TILT-CONFIG-Setup-' + VERSAO + '.parteNdeM.zip` (todas, de 1 a M) para a mesma pasta.', 'baixar'),
  NOTA('quem puder baixar arquivos grandes pode baixar direto o `PAN-TILT-CONFIG-Setup-' + VERSAO + '.exe` e ir para o ' + 'passo ' + (nStep + 3) + '.'),
  STEP('**Selecionar** todas as partes, **clicar** com o botão direito e **escolher** **Extrair tudo…**, com o mesmo destino para todas.'),
  STEP('Na pasta de destino, **executar** `JUNTAR-E-INSTALAR.bat`.'),
  VER('a janela mostra "Instalador montado e conferido" e o instalador abre sozinho. Se faltar alguma parte, a janela diz qual.'),
  STEP('Se aparecer "O Windows protegeu o computador", **clicar** em **Mais informações** e depois em **Executar assim mesmo**.', 'smartscreen'),
  NOTA('o aviso aparece porque o instalador não tem assinatura digital.'),
  STEP('No Controle de Conta de Usuário, **clicar** em **Sim**.'),
  STEP('No assistente de instalação, **clicar** em **Próximo**, **marcar** "Eu aceito os termos do Acordo de Licença" e **clicar** em **Próximo**.'),
  STEP('Em **Escolher Componentes**, **manter** marcados o programa e o atalho na Área de Trabalho e **clicar** em **Próximo**.'),
  STEP('**Manter** a pasta proposta (`C:\\Program Files\\PAN-TILT CONFIG`) e **clicar** em **Instalar**.'),
  VER('a barra de progresso chega ao fim e a tela "Instalação concluída" abre sozinha.'),
  STEP('**Desmarcar** "Abrir o PAN-TILT CONFIG agora" e **clicar** em **Concluir**.'),
  STEP('No menu Iniciar, **abrir** **PAN-TILT CONFIG › Verificar instalação**.'),
  VER('a janela do programa abre e fecha sozinha e a janela de texto mostra "INSTALACAO OK".'),
  NOTA('o passo a passo completo, com as telas do assistente, está no Procedimento de Instalação (PI). Para atualizar para uma versão nova, executar o instalador novo: ele substitui a versão anterior e mantém a senha da engenharia e os dados do operador. Para remover, usar **Configurações › Aplicativos › PAN-TILT CONFIG › Desinstalar**.'),

  H1('6 PREPARAÇÃO'),
  STEP('**Desligar** a saída da fonte (OUTPUT OFF).', 'prep'),
  STEP('**Conferir** que o curso completo dos dois eixos está livre.'),
  STEP('**Ligar** o conversor SP390A-R2 à porta host do PTU conforme o ' + quadro('ligacao') + '.'),
  STEP('**Conectar** o conversor a uma porta USB do notebook.'),
  STEP('**Abrir** o Gerenciador de Dispositivos (tecla Windows + X › Gerenciador de Dispositivos).'),
  STEP('**Expandir** "Portas (COM e LPT)" e **anotar** a porta "USB Serial Port (COMx)".', 'com'),
  VER('o conversor aparece como USB Serial Port (' + fig('gerenciador') + ').'),
  ...FIG('gerenciador', 'Gerenciador de Dispositivos com o conversor como USB Serial Port (COM10)', 'f2_gerenciador.png', 4.2,
    'captura de tela do Gerenciador de Dispositivos do Microsoft Windows, do procedimento anterior (' + ANO + ').'),
  STEP('**Ajustar** a fonte conforme o manual do PTU e **ligar** a saída (OUTPUT ON).'),
  STEP('**Aguardar** os eixos pararem (fim do movimento inicial de reset).'),
  STEP('**Abrir** o PAN-TILT CONFIG pelo atalho da Área de Trabalho ou pelo menu Iniciar.'),
  VER('o programa abre no modo **PRODUÇÃO** (botão laranja), com o painel "PROCEDIMENTO DE CONFIGURAÇÃO E TESTE" à esquerda e o campo Teclado desabilitado (' + fig('janela') + ').'),
  ...FIG('janela', 'PAN-TILT CONFIG no modo PRODUÇÃO, comunicação parada', 'f3_janela.png', 6.1),
  STEP('**Selecionar** em **Porta** a COM anotada no ' + passo('com') + '.'),
  STEP('**Selecionar** **Baud** = 9600.'),
  VER('a barra mostra "8-N-1 · sem fluxo" (' + fig('barra') + ').'),
  ...FIG('barra', 'Barra superior: modo, Porta, Baud, Iniciar comunicação, Log em arquivo, GRAVAR NO PTU (DS) e PARAR', 'f4_barra.png', 6.1),
  NOTA('para guardar também toda a comunicação em texto, clicar em **Log em arquivo** e salvar (opcional; a folha de resultados já registra o procedimento).'),

  H1('7 DADOS DO PAN-TILT E DO RESPONSÁVEL'),
  STEP('Em **DADOS DO PAN-TILT**, **conferir** o **Modelo / PN** (vem preenchido com PTU-D300E; corrigir se for outro PN).', 'dados'),
  STEP('**Digitar** o **Nº de série** do PTU, conforme a etiqueta.'),
  NOTA('campo obrigatório: sem ele o procedimento não inicia.'),
  STEP('Em **RESPONSÁVEL (OPCIONAL)**, **digitar** o **Operador** e o **IF**, se for o caso.'),
  VER('os campos preenchidos (' + fig('dados') + '). Data e hora não são digitadas: entram sozinhas na folha de resultados.'),
  ...FIG('dados', 'Dados do pan-tilt, responsável e painel do procedimento', 'f5_dados.png', 2.9),

  H1('8 EXECUÇÃO AUTOMÁTICA'),
  STEP('**Clicar** em **▶ Iniciar procedimento**.', 'iniciar'),
  NOTA('se a comunicação estiver parada, o programa a inicia nesse momento.'),
  STEP('Na janela de confirmação (' + fig('confirma') + '), **conferir** que o curso está livre e **clicar** em **Sim**.'),
  ...FIG('confirma', 'Confirmação antes de iniciar o procedimento', 'f6_confirma.png', 4.0),
  STEP('**Aguardar**, sem clicar em nada. O programa lê o firmware (V) e a configuração atual e aplica a configuração de produção: `DF`, `DS`, `RPS500`, `RTS500`, `DS`.'),
  VER('a coluna **Resultado** da tabela passa a **OK** em cada etapa e cada comando aparece em [TX] (laranja) com a resposta em [RX] (azul) na área de comunicação.'),
  STEP('Quando aparecer o aviso laranja **"RESET EM ANDAMENTO (R)"** (' + fig('reset') + '), **manter** o curso livre e **aguardar** os eixos irem aos limites e voltarem.'),
  NOTA('o programa espera o fim do reset por até 2 minutos.'),
  ...FIG('reset', 'Reset (R) em andamento, depois da configuração de produção gravada', 'f7_reset.png', 6.1),
  STEP('**Aguardar** os movimentos, um eixo de cada vez: o **pan** vai a **+20°** (1689 contagens) e a **−20°** (−1689); depois o **tilt** vai a **+20°** e a **−20°**. O programa confere a posição depois de cada movimento.'),
  STEP('**Aguardar** o **novo reset (R)**: o aviso laranja "RESET EM ANDAMENTO" aparece de novo e os eixos vão aos limites e voltam.'),
  STEP('**Aguardar** as verificações finais: resolução (`PR`, `TR`), limites (`PN`, `PX`, `TN`, `TX`) e velocidade de reset (`RPS`, `RTS`).'),
  VER('o resultado **APROVADO** em verde abaixo da tabela (' + fig('aprovado') + '). A folha de resultados abre sozinha.'),
  ...FIG('aprovado', 'Procedimento concluído com resultado APROVADO', 'f8_aprovado.png', 6.1),

  H1('9 FOLHA DE RESULTADOS'),
  STEP('Na folha de resultados (' + fig('folha') + '), **conferir** o resultado APROVADO e os valores da ' + tabela('verif') + '; depois, o Nº de série, a data, a hora e o firmware.', 'folha'),
  ...TABELA('verif', 'Verificações principais da folha e valores exigidos pela configuração de produção', [3300, 1300, 2300, W - 6900],
    ['VERIFICAÇÃO', 'COMANDO', 'EXIGIDO', 'ONDE NA FOLHA'], [
    ['Resolução do pan e do tilt ("/contagem)', 'PR, TR', '42.631579', 'Seção 1'],
    ['Limite mínimo / máximo do pan', 'PN, PX', '−14186 / 14186', 'Seção 1'],
    ['Limite mínimo / máximo do tilt', 'TN, TX', '−7599 / 2533', 'Seção 1'],
    ['Velocidade de reset do pan / tilt', 'RPS, RTS', '500 / 500', 'Seção 1'],
    ['Posição do pan e do tilt em +20° e −20°', 'PP, TP', '1689 / −1689', 'Seção 2'],
  ], { center: [1, 2, 3] }),
  STEP('**Clicar** em **Salvar PDF…**, **escolher** a pasta e **clicar** em **Salvar**.'),
  NOTA('o nome já vem pronto: `PTU-D300E_<nº de série>_<AAAAMMDD-HHMM>_configuracao-teste.pdf`.'),
  STEP('**Clicar** em **Fechar**.'),
  NOTA('a folha pode ser aberta de novo por **Ver folha de resultados** ou Ctrl+R, até iniciar outro procedimento.'),
  ...FIG('folha', 'Folha de resultados APROVADO, com as verificações principais primeiro', 'f9_folha.png', 3.7),

  H1('10 RESULTADO REPROVADO OU INTERROMPIDO'),
  STEP('Na folha, **ler** em **FALHAS E AVISOS DETECTADOS** qual verificação falhou e o valor obtido (' + fig('reprovado') + ').'),
  STEP('**Salvar** o PDF da folha, como registro da tentativa.'),
  STEP('**Corrigir** a causa conforme o ' + quadro('problemas') + ' e **repetir** a partir do ' + passo('iniciar') + '.'),
  ...FIG('reprovado', 'Folha de resultados REPROVADO (limite mínimo do tilt lido −7600, exigido −7599)', 'f10_reprovado.png', 5.0),

  H1('11 ENCERRAMENTO'),
  STEP('**Clicar** em **Parar comunicação**.'),
  STEP('Se o log foi ligado, **clicar** em **Log em arquivo** para fechar o registro.'),
  STEP('**Fechar** o PAN-TILT CONFIG.'),
  STEP('**Desligar** a saída da fonte e **desconectar** o conversor.'),
  STEP('**Arquivar** o PDF da folha de resultados (e o log, se houver).'),

  H1('12 RESOLUÇÃO DE PROBLEMAS'),
  ...QUADRO('problemas', 'Resolução de problemas', [3100, W - 3100], ['SINTOMA', 'AÇÃO'], [
    ['JUNTAR-E-INSTALAR.bat diz que falta uma parte', 'Baixar a parte indicada, extraí-la na mesma pasta e executar o .bat de novo.'],
    ['JUNTAR-E-INSTALAR.bat diz "corrompido"', 'Apagar as partes, baixar todas de novo e repetir a partir do ' + passo('baixar') + '.'],
    ['"Verificar instalação" sem INSTALACAO OK', 'Desinstalar pelo menu Configurações › Aplicativos, instalar de novo e repetir a verificação. Persistindo, informar a engenharia.'],
    ['A COM não aparece na lista', 'Reconectar o conversor. Conferir no Gerenciador de Dispositivos. Clicar no botão de atualizar a lista, ao lado de Porta.'],
    ['"Preencha o Nº de série…" ao iniciar', 'Digitar o Nº de série em DADOS DO PAN-TILT e clicar de novo em ▶ Iniciar procedimento.'],
    ['"Não foi possível iniciar"', 'Fechar outro programa que use a porta (por exemplo, o Docklight). Conferir a COM. Tentar de novo.'],
    ['INTERROMPIDO, "sem resposta em 5 s", logo na etapa 1', 'Verificar, nesta ordem: PTU energizado; COM correta; Baud 9600; GND ligado. Inverter os fios A e B. Repetir a partir do ' + passo('iniciar') + '.'],
    ['Etapa 1 (versão do firmware) com AVISO', 'Nenhuma: o procedimento continua. Registrar a versão lida na folha.'],
    ['FALHA em DF, DS, RPS ou RTS (resposta "!")', 'O procedimento para antes do reset. Anotar a resposta da folha, informar a engenharia e repetir a partir do ' + passo('iniciar') + '.'],
    ['FALHA "o reset não terminou em 120 s"', 'Conferir o curso livre e a alimentação. Repetir a partir do ' + passo('iniciar') + '. Se o PTU aceitou o R com "*" e não mandou o fim do reset, informar a engenharia.'],
    ['FALHA "o movimento não terminou em 60 s"', 'Conferir obstrução mecânica e alimentação. Repetir a partir do ' + passo('iniciar') + '.'],
    ['FALHA na posição em +20° ou −20°', 'Conferir obstrução e carga no eixo indicado. Repetir a partir do ' + passo('iniciar') + '. Se repetir, informar a engenharia.'],
    ['FALHA em resolução (PR/TR) ou limites (PN, PX, TN, TX)', 'Não reprogramar. Informar a engenharia com o PDF da folha (valor obtido × exigido).'],
    ['FALHA em RPS ou RTS na verificação final', 'O DS não gravou. Repetir a partir do ' + passo('iniciar') + '.'],
    ['INTERROMPIDO, "comunicação perdida"', 'Reconectar o cabo USB, selecionar a COM de novo e repetir a partir do ' + passo('iniciar') + '.'],
    ['"Não foi possível gravar" ao salvar o PDF', 'Fechar o PDF se estiver aberto no leitor, ou escolher outra pasta, e clicar de novo em Salvar PDF….'],
  ]),
];

const numbering = { config: [
  { reference: 'passo', levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 567, hanging: 567 } }, run: { font: FONT, bold: true, size: PT } } }] },
] };

const doc = new Document({
  title: 'Procedimento de configuração e teste do PTU-D300E com o PAN-TILT CONFIG',
  creator: 'PAN-TILT CONFIG',
  styles: { default: { document: { run: { font: FONT, size: PT } },
    heading1: { run: { font: FONT, size: PT, bold: true, color: '000000' },
      paragraph: { spacing: { before: L15, after: L15, line: L15 }, keepNext: true } } } },
  numbering,
  sections: [{ properties: { page: { size: { width: 11906, height: 16838 },
      margin: { top: 3 * CM, left: 3 * CM, bottom: 2 * CM, right: 2 * CM, header: Math.round(1.1 * CM), footer: Math.round(0.8 * CM) } } },
    headers: { default: header }, footers: { default: footer }, children: body }],
});
Packer.toBuffer(doc).then(b => { fs.writeFileSync(OUT, b); console.log('ok', OUT, '-', nStep, 'passos'); });

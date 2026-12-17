// Procedimento de instalação do PAN-TILT CONFIG pelo instalador .exe (NSIS).
// Mesma formatação ABNT e mesmo formulário (cabeçalho/rodapé) do PTC (make_doc.js).
// Tudo o que o texto afirma sobre o assistente vem de build/installer_ptu/PAN-TILT-CONFIG.nsi
// e de build/installer_ptu/make_installer.py (JUNTAR-E-INSTALAR.bat, Verificar instalacao.bat).
//
// Uso: node build/procedimento/make_doc_instalacao.js <saida.docx> [versao] [sha256] [nº de partes] [pasta das telas]
// As telas (build/procedimento/telas_instalador/) são capturas do instalador real rodando no Wine.
const fs = require('fs');
const path = require('path');
const D = require('docx');
const { Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, AlignmentType,
  ImageRun, Header, Footer, PageNumber, BorderStyle, ShadingType, LevelFormat, VerticalAlign, HeadingLevel } = D;

const OUT = process.argv[2];
const VERSAO = process.argv[3] || '0.7.2';
const SHA = process.argv[4] || '';
const PARTES = process.argv[5] || 'M';
const TELAS = process.argv[6] || path.join(__dirname, 'telas_instalador');
const ANO = String(new Date().getFullYear());
const EXE = 'PAN-TILT-CONFIG-Setup-' + VERSAO + '.exe';
const PASTA = 'C:\\Program Files\\PAN-TILT CONFIG';

// ---------------------------------------------------------------- formatação ABNT (igual ao PTC)
const FONT = 'Arial';
const PT = 24, PT_SM = 20;
const L15 = 360, L1 = 240;
const CM = 567;
const W = 11906 - 3 * CM - 2 * CM;
const bd = { style: BorderStyle.SINGLE, size: 4, color: '000000' };
const borders = { top: bd, bottom: bd, left: bd, right: bd };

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
const P = (s, o = {}) => new Paragraph({ children: runs(s), alignment: AlignmentType.JUSTIFIED,
  indent: { firstLine: o.noIndent ? 0 : 709 }, spacing: { after: 0, line: L15 }, keepNext: o.keepNext });
const H1 = s => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [t(s, { bold: true })],
  spacing: { before: L15, after: L15, line: L15 }, keepNext: true });
const H2 = s => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [t(s, { bold: true })],
  spacing: { before: L15, after: 120, line: L15 }, keepNext: true });
const spacer = () => new Paragraph({ children: [], spacing: { after: 0, line: L15 } });
const LI = s => new Paragraph({ children: runs(s), alignment: AlignmentType.JUSTIFIED, spacing: { after: 0, line: L15 } });

const STEPNO = {}; let nStep = 0;
const FIGS = ['boasvindas', 'licenca', 'componentes', 'pasta', 'instalando', 'concluida', 'u_boasvindas', 'u_confirmar', 'u_desinstalando', 'u_concluida'];
const fig = k => { const i = FIGS.indexOf(k); if (i < 0) throw new Error('figura ' + k); return 'Figura ' + (i + 1); };
const QUADROS = ['siglas', 'requisitos', 'ti', 'assistente', 'componentes', 'resultado', 'problemas'];
const quadro = k => { const i = QUADROS.indexOf(k); if (i < 0) throw new Error('quadro ' + k); return 'Quadro ' + (i + 1); };
const passo = k => { if (!(k in STEPNO)) throw new Error('passo ' + k + ' ainda não definido'); return 'passo ' + STEPNO[k]; };
const secao = { ti: 5, obter: 6, instalar: 7, verificar: 8, atualizar: 9, remover: 10, silenciosa: 11, problemas: 12 };

const IDENT = s => new Paragraph({ children: [t(s, { size: PT_SM, bold: true })], alignment: AlignmentType.CENTER,
  spacing: { before: 240, after: 60, line: L1 }, keepNext: true, keepLines: true });
const FONTE = s => new Paragraph({ children: [t('Fonte: ', { size: PT_SM, bold: true }), t(s, { size: PT_SM })],
  alignment: AlignmentType.CENTER, spacing: { before: 60, after: 240, line: L1 } });
const FONTE_AUTOR = 'elaborado pelo autor (' + ANO + ').';
const FONTE_NSIS = 'elaborado pelo autor a partir do script do instalador ' + VERSAO + ' (' + ANO + ').';

const FONTE_TELA = 'captura de tela do instalador ' + VERSAO + ' (' + ANO + ').';
function pngSize(file) { const b = fs.readFileSync(file); return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) }; }
function FIG(key, titulo, file, widthIn = 4.6) {
  const f = path.join(TELAS, file); const { w, h } = pngSize(f); const px = Math.round(widthIn * 96);
  return [IDENT(fig(key) + ' – ' + titulo),
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { after: 0 },
      children: [new ImageRun({ type: 'png', data: fs.readFileSync(f), transformation: { width: px, height: Math.round(px * h / w) } })] }),
    FONTE(FONTE_TELA)];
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
function QUADRO(key, titulo, widths, head, rows, o = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  return [IDENT(quadro(key) + ' – ' + titulo), new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    alignment: AlignmentType.CENTER,
    rows: [new TableRow({ tableHeader: true, cantSplit: true, children: head.map((h, i) => cell(h, widths[i], { bold: true, fill: 'D9D9D9', align: AlignmentType.CENTER })) }),
      ...rows.map(r => new TableRow({ cantSplit: true, children: r.map((c, i) => cell(c, widths[i],
        { align: (o.center || []).includes(i) ? AlignmentType.CENTER : AlignmentType.LEFT, mono: (o.mono || []).includes(i) })) }))] }),
    FONTE(o.fonte || FONTE_AUTOR)];
}

// ---------------------------------------------------------------- cabeçalho / rodapé (formulário da empresa)
const TITLE = 'TÍTULO: PROCEDIMENTO DE INSTALAÇÃO DO PAN-TILT CONFIG ' + VERSAO + ' (INSTALADOR .EXE)';
const hw = [Math.round(W * 0.46), 0, 0, 0]; hw[1] = hw[2] = Math.floor((W - hw[0]) / 3); hw[3] = W - hw[0] - hw[1] * 2;
const header = new Header({ children: [new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: hw, rows: [
  new TableRow({ children: [cell('', hw[0], { rowSpan: 3 }), cell(TITLE, hw[1] * 2 + hw[3], { span: 3, bold: true, size: 16 })] }),
  new TableRow({ children: [cell('TIPO: PI', hw[1], { size: 16 }), cell('REVISÃO: 00', hw[2], { size: 16 }), cell('FOLHA:', hw[3], { size: 16 })] }),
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

// ---------------------------------------------------------------- blocos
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
const CMD = s => new Paragraph({ children: [mono(s, { size: PT_SM })], indent: { left: 567 },
  spacing: { before: 60, after: 60, line: L1 }, shading: { fill: 'F2F2F2', type: ShadingType.CLEAR, color: 'auto' } });

// ---------------------------------------------------------------- conteúdo
const C3 = [2600, 2900, W - 5500];
const body = [
  H1('1 OBJETIVO'),
  P('Este Procedimento de Instalação (PI) instala, verifica, atualiza e remove o PAN-TILT CONFIG ' + VERSAO + ' em notebooks Windows 10/11 de 64 bits, usando o instalador `' + EXE + '`. O PAN-TILT CONFIG é o programa usado no Procedimento de Configuração e Teste (PTC) do pan-tilt FLIR PTU-D300E.'),
  P('Antes da instalação, a equipe de TI da empresa instala em cada notebook o Python 3.12 e o driver da FTDI do conversor RS-485 (seção ' + secao.ti + '). Depois disso, o instalador do PAN-TILT CONFIG copia tudo o que o programa precisa para rodar.'),
  spacer(),
  box('ATENÇÃO', [
    '**Permissão de administrador:** a instalação, a atualização e a remoção pedem a senha ou a confirmação de um administrador do Windows.',
    '**Fechar o programa:** fechar o PAN-TILT CONFIG antes de instalar, atualizar ou remover.',
    '**Arquivo sem assinatura digital:** o Windows pode mostrar "O Windows protegeu o computador". Executar somente o instalador obtido da fonte oficial e conferido pelo SHA-256 (' + 'seção ' + secao.obter + ').',
  ], 'FDE9D9'),
  spacer(),
  box('NOTA SOBRE AS TELAS', 'As figuras são capturas do instalador ' + VERSAO + ' real. Foram tiradas fora do Windows (Wine), por isso a moldura das janelas e a fonte podem parecer um pouco diferentes no Windows 10/11; os textos, opções e botões são os mesmos. Os avisos do próprio Windows (SmartScreen e UAC) não aparecem nas figuras.', 'FFF2CC'),

  H1('2 DOCUMENTOS DE REFERÊNCIA'),
  LI('a) PTC – Procedimento de configuração e teste do pan-tilt FLIR PTU-D300E com o PAN-TILT CONFIG, revisão 07;'),
  LI('b) ABNT NBR 14724 e ABNT NBR 6024, usadas na apresentação deste documento.'),

  H1('3 SIGLAS E TERMOS'),
  ...QUADRO('siglas', 'Siglas e termos', [2400, W - 2400], ['SIGLA / TERMO', 'SIGNIFICADO'], [
    ['PI', 'Procedimento de Instalação (este documento)'],
    ['PTC', 'Procedimento de Configuração e Teste'],
    ['UAC', 'Controle de Conta de Usuário do Windows (janela que pede confirmação de administrador)'],
    ['SmartScreen', 'Proteção do Windows que avisa ao abrir um programa sem assinatura digital'],
    ['TI', 'Equipe de Tecnologia da Informação da empresa (administra os notebooks)'],
    ['FTDI', 'Fabricante do chip USB-serial do conversor RS-485; o driver dele cria a porta COM no Windows'],
    ['VCP', 'Virtual COM Port: driver que faz o conversor USB aparecer como porta COM'],
    ['SHA-256', 'Código de conferência do arquivo: se um único byte mudar, o código muda'],
    ['Assistente', 'Sequência de telas do instalador (Próximo, Instalar, Concluir)'],
  ]),

  H1('4 REQUISITOS'),
  ...QUADRO('requisitos', 'Requisitos do notebook e arquivos', [2600, W - 2600], ['ITEM', 'REQUISITO'], [
    ['Sistema operacional', 'Windows 10 ou Windows 11, **64 bits**. Em 32 bits ou Windows mais antigo o instalador para com aviso.'],
    ['Usuário', 'Conta com permissão de administrador, ou um administrador presente para confirmar o UAC.'],
    ['Espaço em disco', 'Cerca de 100 MB livres na unidade C: (programa instalado com cerca de 80 MB).'],
    ['Instalado pela TI', 'Python 3.12 (64 bits) e driver VCP da FTDI do conversor RS-485, conforme a seção ' + secao.ti + ' (' + quadro('ti') + ').'],
    ['Arquivo', '`' + EXE + '` (cerca de 20 MB) **ou** as ' + PARTES + ' partes `' + 'PAN-TILT-CONFIG-Setup-' + VERSAO + '.parteNdeM.zip` (cada uma menor que 4 MB).'],
    ['Conferência', 'SHA-256 do instalador ' + VERSAO + ':' + (SHA ? ' `' + SHA + '`' : ' conforme o arquivo SHA256.txt da versão.')],
  ]),

  H1('5 PRÉ-REQUISITOS A CARGO DA TI'),
  P('Antes da instalação do PAN-TILT CONFIG, a **equipe de TI** da empresa deve instalar em cada notebook os dois itens do ' + quadro('ti') + '. As duas instalações exigem permissão de administrador e são feitas **uma única vez** por notebook. O operador não executa esta seção.'),
  ...QUADRO('ti', 'Itens instalados pela TI', [2500, 2400, W - 4900], ['ITEM', 'ORIGEM', 'PARA QUE SERVE'], [
    ['Python 3.12 (64 bits)', 'python.org › Downloads › Windows (instalador de 64 bits)', 'Ambiente Python exigido pela empresa no notebook do pan-tilt.'],
    ['Driver VCP da FTDI', 'ftdichip.com › Drivers › VCP Drivers (Windows, executável de instalação)', 'Faz o conversor USB/RS-485 aparecer como porta COM ("USB Serial Port"). Sem ele, a porta não aparece no PAN-TILT CONFIG.'],
  ]),
  H2('5.1 Python 3.12'),
  STEP('**Baixar** o instalador do Python 3.12 para Windows **64 bits** em python.org (ou da área de software homologado da TI).', 'python'),
  STEP('**Executar** o instalador como administrador, **marcar** "Add python.exe to PATH" e **escolher** **Customize installation**.'),
  STEP('Em **Advanced Options**, **marcar** "Install Python 3.12 for all users" e **clicar** em **Install**.'),
  STEP('**Abrir** um Prompt de Comando novo e **executar**:'),
  CMD('py --version'),
  VER('a resposta é "Python 3.12" seguido do número da revisão (por exemplo, "Python 3.12.8").'),
  NOTA('o PAN-TILT CONFIG traz o próprio Python embutido na pasta `runtime` e não depende desta instalação para abrir; o Python 3.12 do sistema fica disponível para as ferramentas da empresa.'),
  H2('5.2 Driver VCP da FTDI do conversor RS-485'),
  STEP('**Baixar** de ftdichip.com (Drivers › VCP Drivers) o instalador do driver para Windows (arquivo executável, "setup executable").', 'ftdi'),
  STEP('Com o conversor **desconectado**, **executar** o instalador como administrador, **clicar** em **Extract**, **Next**, **aceitar** a licença e **clicar** em **Next** e **Finish**.'),
  STEP('**Conectar** o conversor USB/RS-485 a uma porta USB do notebook e **aguardar** alguns segundos.'),
  STEP('**Abrir** o Gerenciador de Dispositivos (tecla Windows + X › Gerenciador de Dispositivos) e **expandir** "Portas (COM e LPT)".'),
  VER('aparece "USB Serial Port (COMx)" sem ponto de exclamação amarelo, e em "Controladores USB" aparece "USB Serial Converter". Anotar o número da COM: é o que o operador escolhe em **Porta** no PAN-TILT CONFIG.'),
  NOTA('em notebooks com acesso ao Windows Update o driver pode se instalar sozinho ao conectar o conversor; mesmo assim, conferir o Gerenciador de Dispositivos. A COM fica associada à porta USB: usar sempre a mesma porta USB evita que o número mude.'),
  STEP('**Desconectar** o conversor. Os pré-requisitos estão prontos; seguir na seção ' + secao.obter + '.'),

  H1('6 OBTER E CONFERIR O INSTALADOR'),
  P('Usar a opção A quando for possível copiar o arquivo de 20 MB inteiro; caso contrário, usar a opção B (partes menores que 4 MB).'),
  H2('6.1 Opção A – arquivo .exe'),
  STEP('**Copiar** `' + EXE + '` e o `SHA256.txt` da versão para uma pasta do notebook (por exemplo, Downloads).', 'copiar'),
  STEP('**Abrir** o Prompt de Comando nessa pasta (na barra de endereço do Explorador de Arquivos, **digitar** `cmd` e **teclar** Enter).'),
  STEP('**Executar** o comando abaixo:'),
  CMD('certutil -hashfile ' + EXE + ' SHA256'),
  VER('o código mostrado é igual ao do `SHA256.txt`' + (SHA ? ' (`' + SHA.slice(0, 8) + '…' + SHA.slice(-8) + '`)' : '') + '. Se for diferente, **não instalar**: copiar o arquivo de novo.'),
  STEP('**Ir** para a seção ' + secao.instalar + '.'),
  H2('6.2 Opção B – partes menores que 4 MB'),
  STEP('**Baixar** as ' + PARTES + ' partes `PAN-TILT-CONFIG-Setup-' + VERSAO + '.parteNdeM.zip` (todas) para a mesma pasta.', 'baixar'),
  STEP('**Selecionar** todas as partes, **clicar** com o botão direito e **escolher** **Extrair tudo…**, com o mesmo destino para todas.'),
  STEP('Na pasta de destino, **executar** `JUNTAR-E-INSTALAR.bat`.'),
  VER('a janela mostra "Instalador montado e conferido: ' + EXE + '" e o instalador abre sozinho. O .bat confere o SHA-256 e apaga as partes depois de juntar.'),
  NOTA('se a janela disser "Falta a parte N de M", baixar a parte indicada e repetir. Se disser "O instalador montado está corrompido", baixar todas as partes de novo.'),
  STEP('**Seguir** na seção ' + secao.instalar + ' a partir do ' + 'passo ' + (nStep + 3) + ' (o instalador já está aberto).'),

  H1('7 INSTALAR'),
  P('O ' + quadro('assistente') + ' resume as telas do assistente, na ordem em que aparecem.'),
  ...QUADRO('assistente', 'Telas do assistente de instalação ' + VERSAO, C3, ['TELA', 'O QUE APARECE', 'AÇÃO'], [
    ['Versão anterior (só se houver)', '"O PAN-TILT CONFIG x.y.z está instalado e será substituído pela versão ' + VERSAO + '"', 'Fechar o programa e clicar em **OK**'],
    ['Boas-vindas', '"Bem-vindo à instalação do PAN-TILT CONFIG ' + VERSAO + '"', '**Próximo**'],
    ['Acordo de Licença', 'Termos de uso: uso, segurança, configuração do equipamento, garantia e componentes de terceiros', 'Marcar o aceite e clicar em **Próximo**'],
    ['Escolher Componentes', 'Dois componentes (' + quadro('componentes') + ')', 'Manter o padrão e clicar em **Próximo**'],
    ['Escolha o Local da Instalação', 'Pasta `' + PASTA + '`', '**Instalar**'],
    ['Instalando', 'Barra de progresso e lista de arquivos; no fim, "Preparando o programa para abrir mais rápido..."', 'Aguardar (a tela seguinte abre sozinha)'],
    ['Instalação concluída', '"O PAN-TILT CONFIG ' + VERSAO + ' foi instalado." e a opção "Abrir o PAN-TILT CONFIG agora"', 'Desmarcar a opção e clicar em **Concluir**'],
  ], { fonte: FONTE_NSIS }),
  STEP('**Clicar** duas vezes em `' + EXE + '`.', 'executar'),
  STEP('Se aparecer "O Windows protegeu o computador", **clicar** em **Mais informações** e depois em **Executar assim mesmo**.'),
  NOTA('o aviso aparece porque o instalador não tem assinatura digital. Só seguir se o SHA-256 foi conferido (seção ' + secao.obter + ').'),
  STEP('No Controle de Conta de Usuário (UAC), **clicar** em **Sim** (ou **digitar** a senha do administrador).'),
  NOTA('se aparecer "O PAN-TILT CONFIG precisa do Windows 64 bits" ou "… do Windows 10 ou mais novo", o notebook não atende ao ' + quadro('requisitos') + ': parar aqui.'),
  STEP('Se aparecer "O PAN-TILT CONFIG x.y.z está instalado e será substituído pela versão ' + VERSAO + '", **fechar** o PAN-TILT CONFIG, se estiver aberto, e **clicar** em **OK**.'),
  NOTA('a versão anterior é removida em silêncio antes da nova. A senha da engenharia e as preferências do operador são mantidas. Clicar em Cancelar encerra sem mudar nada.'),
  STEP('Na tela de boas-vindas (' + fig('boasvindas') + '), **clicar** em **Próximo**.'),
  ...FIG('boasvindas', 'Tela de boas-vindas do instalador', 'i1_boasvindas.png'),
  STEP('**Ler** os termos de uso, **marcar** "Eu aceito os termos do Acordo de Licença" e **clicar** em **Próximo** (' + fig('licenca') + ').'),
  ...FIG('licenca', 'Acordo de Licença com o aceite marcado', 'i2_licenca.png'),
  STEP('Em **Escolher Componentes** (' + fig('componentes') + '), **manter** as duas opções marcadas, conforme o ' + quadro('componentes') + ', e **clicar** em **Próximo**.', 'componentes'),
  ...FIG('componentes', 'Escolher Componentes: programa e atalho na Área de Trabalho', 'i3_componentes.png'),
  ...QUADRO('componentes', 'Componentes do instalador', [3600, 1500, W - 5100], ['COMPONENTE', 'PADRÃO', 'O QUE FAZ'], [
    ['PAN-TILT CONFIG (obrigatório)', 'marcado, fixo', 'Instala o programa e o Python embutido; cria no menu Iniciar a pasta PAN-TILT CONFIG com o programa, "Verificar instalação" e "Desinstalar PAN-TILT CONFIG".'],
    ['Atalho na Área de Trabalho', 'marcado', 'Cria o atalho PAN-TILT CONFIG na Área de Trabalho de todos os usuários.'],
  ], { center: [1], fonte: FONTE_NSIS }),
  STEP('Em **Escolha o Local da Instalação** (' + fig('pasta') + '), **manter** a pasta `' + PASTA + '` e **clicar** em **Instalar**.'),
  ...FIG('pasta', 'Escolha o Local da Instalação', 'i4_pasta.png'),
  STEP('**Aguardar** o fim da cópia dos arquivos (' + fig('instalando') + ').'),
  ...FIG('instalando', 'Instalação em andamento', 'i5_instalando.png'),
  VER('a barra de progresso chega ao fim e a tela **Instalação concluída** abre sozinha. A última etapa, "Preparando o programa para abrir mais rápido...", pode levar cerca de um minuto.'),
  STEP('Na tela **Instalação concluída**, **desmarcar** "Abrir o PAN-TILT CONFIG agora" e **clicar** em **Concluir** (' + fig('concluida') + ').', 'concluir'),
  ...FIG('concluida', 'Instalação concluída, com "Abrir o PAN-TILT CONFIG agora" desmarcado', 'i6_concluida.png'),

  H1('8 VERIFICAR A INSTALAÇÃO'),
  STEP('No menu Iniciar, **abrir** a pasta **PAN-TILT CONFIG** e **conferir** os atalhos do ' + quadro('resultado') + '.', 'verificar'),
  ...QUADRO('resultado', 'O que a instalação deixa no notebook', [3300, W - 3300], ['LOCAL', 'CONTEÚDO'], [
    ['Menu Iniciar › PAN-TILT CONFIG', 'PAN-TILT CONFIG; Verificar instalação; Desinstalar PAN-TILT CONFIG.'],
    ['Área de Trabalho', 'Atalho PAN-TILT CONFIG (se escolhido).'],
    ['`' + PASTA + '`', 'Pasta `runtime` (programa e Python embutido), `Verificar instalacao.bat` e `Desinstalar.exe`.'],
    ['Configurações › Aplicativos', 'PAN-TILT CONFIG, versão ' + VERSAO + ', com a opção Desinstalar.'],
  ], { fonte: FONTE_NSIS }),
  STEP('**Clicar** em **Verificar instalação**.'),
  VER('a janela do programa abre e fecha sozinha (teste de eco, sem hardware) e a janela de texto mostra "Resultado: OK" e "==== INSTALACAO OK ====".'),
  NOTA('se aparecer "==== FALHOU - código N ====", ver a seção ' + secao.problemas + '.'),
  STEP('**Teclar** qualquer tecla para fechar a janela de texto.'),
  STEP('**Abrir** o PAN-TILT CONFIG pelo atalho da Área de Trabalho (ou pelo menu Iniciar).'),
  VER('a barra de título mostra "PAN-TILT CONFIG ' + VERSAO + '" e o programa abre no modo **PRODUÇÃO**.'),
  STEP('**Fechar** o programa.'),
  STEP('**Conferir** em **Configurações › Aplicativos** que o PAN-TILT CONFIG aparece com a versão ' + VERSAO + '.'),
  NOTA('a instalação está concluída. Para configurar e testar o pan-tilt, seguir o PTC a partir da seção de preparação.'),

  H1('9 ATUALIZAR PARA UMA VERSÃO NOVA'),
  P('A atualização usa o instalador da versão nova; não é preciso desinstalar antes.'),
  STEP('**Fechar** o PAN-TILT CONFIG.', 'atualizar'),
  STEP('**Obter** e **conferir** o instalador novo conforme a seção ' + secao.obter + '.'),
  STEP('**Executar** o instalador novo e **seguir** a seção ' + secao.instalar + '.'),
  VER('aparece a mensagem de substituição da versão anterior; ao clicar em **OK**, a versão anterior é removida e a nova é instalada.'),
  STEP('**Repetir** a seção ' + secao.verificar + '.'),
  NOTA('ficam mantidos: a senha da engenharia, as preferências do operador e os projetos, logs e folhas salvos pelo usuário. A pasta de instalação proposta é a mesma da versão anterior.'),

  H1('10 DESINSTALAR'),
  STEP('**Fechar** o PAN-TILT CONFIG.', 'remover'),
  STEP('**Abrir** **Configurações › Aplicativos**, **localizar** PAN-TILT CONFIG e **clicar** em **Desinstalar** (ou usar menu Iniciar › PAN-TILT CONFIG › **Desinstalar PAN-TILT CONFIG**).'),
  STEP('No UAC, **clicar** em **Sim**.'),
  STEP('Na tela de boas-vindas do desinstalador, **clicar** em **Próximo** (' + fig('u_boasvindas') + ').'),
  ...FIG('u_boasvindas', 'Boas-vindas do desinstalador', 'u1_boasvindas.png'),
  STEP('**Conferir** a pasta e **clicar** em **Desinstalar** (' + fig('u_confirmar') + ').'),
  ...FIG('u_confirmar', 'Confirmação da pasta a desinstalar', 'u2_confirmar.png'),
  STEP('**Aguardar** a remoção dos arquivos (' + fig('u_desinstalando') + ').'),
  ...FIG('u_desinstalando', 'Desinstalação em andamento', 'u3_desinstalando.png'),
  STEP('Na tela final, **clicar** em **Concluir** (' + fig('u_concluida') + ').'),
  ...FIG('u_concluida', 'Desinstalação concluída', 'u4_concluida.png'),
  VER('somem a pasta do menu Iniciar, o atalho da Área de Trabalho, a pasta `' + PASTA + '` e o item em Configurações › Aplicativos.'),
  NOTA('a remoção não apaga a senha da engenharia, as preferências nem os projetos, logs e folhas do usuário em Documentos: são dados do usuário, não do programa.'),

  H1('11 INSTALAÇÃO SILENCIOSA (EQUIPE DE TI)'),
  P('Para instalar em vários notebooks sem o assistente, executar em um Prompt de Comando **aberto como administrador**:'),
  CMD(EXE + ' /S'),
  P('A instalação silenciosa usa os componentes padrão do ' + quadro('componentes') + ' e a pasta `' + PASTA + '`; uma versão anterior é substituída sem pergunta. Para remover em silêncio:'),
  CMD('"' + PASTA + '\\Desinstalar.exe" /S'),
  NOTA('depois da instalação silenciosa, executar a seção ' + secao.verificar + ' em cada notebook.'),

  H1('12 RESOLUÇÃO DE PROBLEMAS'),
  ...QUADRO('problemas', 'Resolução de problemas da instalação', [3400, W - 3400], ['SINTOMA', 'AÇÃO'], [
    ['SHA-256 diferente do SHA256.txt', 'Não instalar. Copiar ou baixar o instalador de novo e repetir a conferência (' + passo('copiar') + ').'],
    ['JUNTAR-E-INSTALAR.bat: "Falta a parte N de M"', 'Baixar a parte indicada, extraí-la na mesma pasta e executar o .bat de novo.'],
    ['JUNTAR-E-INSTALAR.bat: "corrompido"', 'Apagar as partes, baixar todas de novo e repetir a partir do ' + passo('baixar') + '.'],
    ['"O Windows protegeu o computador" sem o botão Executar assim mesmo', 'Clicar primeiro em **Mais informações**. Se a política da empresa bloquear, pedir à TI a liberação do instalador conferido.'],
    ['UAC pede senha que o operador não tem', 'Chamar um administrador do notebook (ou a TI) para confirmar.'],
    ['"O PAN-TILT CONFIG precisa do Windows 64 bits" ou "… do Windows 10 ou mais novo"', 'O notebook não atende ao ' + quadro('requisitos') + '. Usar outro notebook.'],
    ['Erro ao gravar arquivos durante a instalação', 'Fechar o PAN-TILT CONFIG e clicar em **Repetir**. Persistindo, reiniciar o notebook e instalar de novo.'],
    ['A COM do conversor não aparece, ou aparece com ponto de exclamação amarelo', 'Driver da FTDI ausente ou com erro: a TI reinstala o driver (' + passo('ftdi') + ') e confere o Gerenciador de Dispositivos com o conversor conectado.'],
    ['"py" não é reconhecido no Prompt de Comando', 'Python 3.12 não instalado ou sem PATH: a TI repete a seção 5.1 (' + passo('python') + ').'],
    ['"Verificar instalação" mostra FALHOU', 'Desinstalar (seção ' + secao.remover + '), instalar de novo e repetir a verificação. Persistindo, informar a engenharia com a mensagem mostrada.'],
    ['O programa não abre pelo atalho', 'Executar "Verificar instalação". Se der OK, abrir de novo pelo menu Iniciar; se não, reinstalar.'],
  ]),
];

const numbering = { config: [
  { reference: 'passo', levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 567, hanging: 567 } }, run: { font: FONT, bold: true, size: PT } } }] },
] };

const doc = new Document({
  title: 'Procedimento de instalação do PAN-TILT CONFIG ' + VERSAO,
  creator: 'PAN-TILT CONFIG',
  styles: { default: { document: { run: { font: FONT, size: PT } },
    heading1: { run: { font: FONT, size: PT, bold: true, color: '000000' },
      paragraph: { spacing: { before: L15, after: L15, line: L15 }, keepNext: true } },
    heading2: { run: { font: FONT, size: PT, bold: true, color: '000000' },
      paragraph: { spacing: { before: L15, after: 120, line: L15 }, keepNext: true } } } },
  numbering,
  sections: [{ properties: { page: { size: { width: 11906, height: 16838 },
      margin: { top: 3 * CM, left: 3 * CM, bottom: 2 * CM, right: 2 * CM, header: Math.round(1.1 * CM), footer: Math.round(0.8 * CM) } } },
    headers: { default: header }, footers: { default: footer }, children: body }],
});
Packer.toBuffer(doc).then(b => { fs.writeFileSync(OUT, b); console.log('ok', OUT, '-', nStep, 'passos'); });

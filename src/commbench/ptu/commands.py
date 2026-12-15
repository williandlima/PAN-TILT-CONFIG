"""Lista de comandos ASCII do PTU-D300E mostrada em Ajuda.

Fonte: docs/PROTOCOL.md do PAN-TILT-SIMULATOR, que registra a proveniência de
cada comando, e o procedimento PTC do operador (RPS/RTS, feito com o Docklight
numa unidade com firmware v3.5.0). O manual oficial da FLIR não está acessível
neste ambiente, então nada aqui foi lido dele diretamente: cada comando carrega
a marca de confirmação da fonte, para o operador saber em que confiar.

Não acrescente comando sem fonte. Um comando errado na Ajuda vira um comando
errado digitado no equipamento real.
"""

from dataclasses import dataclass

CONFIRMADO = "✅"     # driver que fala com PTU real, foto do manual ou procedimento PTC
FAMILIA = "🟡"        # nomenclatura da família DPCL, sem confirmação byte a byte
ADOTADO = "⚠️"        # semântica adotada do PAN-TILT-COMMANDER, sem documento oficial

LEGENDA = {
    CONFIRMADO: "confirmado (driver que conversa com PTU real, foto do manual ou procedimento PTC)",
    FAMILIA: "nome da família DPCL, sem confirmação byte a byte — teste antes de confiar",
    ADOTADO: "comportamento adotado do PAN-TILT-COMMANDER, sem documento oficial",
}


@dataclass(frozen=True)
class Cmd:
    grupo: str
    comando: str
    descricao: str
    exemplo: str
    marca: str


_P = "Posição"
_V = "Velocidade e aceleração"
_L = "Limites de curso"
_R = "Reset"
_M = "Modos e configuração"
_G = "Gravação e padrões"
_S = "Serial e informações"
_GPM = "Geo Pointing Module (opcional)"

COMANDOS: list[Cmd] = [
    # ---- posição
    Cmd(_P, "PP / TP", "Posição absoluta em contagens. Sem valor: lê a posição atual", "PP1500  TP-300  PP", CONFIRMADO),
    Cmd(_P, "PO / TO", "Deslocamento relativo de posição. Sem valor: lê a posição alvo", "PO100  TO-50", CONFIRMADO),
    Cmd(_P, "B", "Move os dois eixos num só comando: pan, tilt, vel. pan, vel. tilt", "B1000,-500,800,800", CONFIRMADO),
    Cmd(_P, "A", "Aguarda o fim do movimento antes de responder", "A", CONFIRMADO),
    Cmd(_P, "H", "Para os dois eixos (halt)", "H", CONFIRMADO),
    Cmd(_P, "HP / HT", "Para só o pan / só o tilt", "HP", FAMILIA),
    Cmd(_P, "I / S", "Execução imediata / escrava (com S, os movimentos só partem no A)", "S", CONFIRMADO),
    Cmd(_P, "PR / TR", "Resolução em segundos de arco por contagem (só leitura)", "PR", CONFIRMADO),
    # ---- velocidade
    Cmd(_V, "PS / TS", "Velocidade desejada (contagens/s). Sem valor: lê", "PS1000  TS", CONFIRMADO),
    Cmd(_V, "PD / TD", "Ajuste relativo de velocidade. Sem valor: lê a velocidade instantânea", "PD100", CONFIRMADO),
    Cmd(_V, "PU / TU", "Limite superior de velocidade", "PU2000", CONFIRMADO),
    Cmd(_V, "PL / TL", "Limite inferior de velocidade", "PL100", FAMILIA),
    Cmd(_V, "PA / TA", "Aceleração (contagens/s²)", "PA2000", FAMILIA),
    Cmd(_V, "PB / TB", "Velocidade base da rampa", "PB200", FAMILIA),
    # ---- limites
    Cmd(_L, "PN / TN", "Lê o limite mínimo de curso em vigor", "PN", CONFIRMADO),
    Cmd(_L, "PX / TX", "Lê o limite máximo de curso em vigor", "PX", CONFIRMADO),
    Cmd(_L, "PNU / TNU", "Limite mínimo de usuário. Sem valor: lê", "PNU-5000", CONFIRMADO),
    Cmd(_L, "PXU / TXU", "Limite máximo de usuário. Sem valor: lê", "PXU5000", CONFIRMADO),
    Cmd(_L, "L / LE / LU / LD", "Lê o modo de limite / usa limites de fábrica / de usuário / desliga os limites", "LU", CONFIRMADO),
    # ---- reset
    Cmd(_R, "R", "Executa o reset: os eixos vão até os limites. Resposta !T!T!P!P*", "R", CONFIRMADO),
    Cmd(_R, "RPS / RTS", "Velocidade de reset do pan / do tilt. Sem valor: lê", "RPS500  RTS", CONFIRMADO),
    Cmd(_R, "RE / RP / RT / RD", "Define o que o próximo R reseta: ambos / pan / tilt / nenhum", "RE", ADOTADO),
    Cmd(_R, "RQ", "Lê o modo de reset em vigor", "RQ", ADOTADO),
    # ---- modos
    Cmd(_M, "C / CI / CV", "Lê o modo / modo posição / modo velocidade contínua", "CI", CONFIRMADO),
    Cmd(_M, "F / FT / FV", "Lê o feedback / resposta tersa / verbosa", "FV", CONFIRMADO),
    Cmd(_M, "E / EE / ED", "Lê o eco / liga / desliga o eco", "EE", CONFIRMADO),
    Cmd(_M, "M / ME / MD", "Lê / liga / desliga o modo monitor (varredura automática)", "MD", CONFIRMADO),
    Cmd(_M, "PM / TM", "Potência em movimento: L (baixa), R (normal), H (alta)", "PMR", FAMILIA),
    Cmd(_M, "PH / TH", "Potência parado: O (desligada), L (baixa), R (normal)", "PHL", FAMILIA),
    Cmd(_M, "WP / WT", "Micropasso: F (inteiro), H (½), Q (¼), E (1/8), A (automático)", "WPH", FAMILIA),
    # ---- gravação
    Cmd(_G, "DS", "Grava como padrão TODOS os parâmetros em vigor (pede confirmação)", "DS", CONFIRMADO),
    Cmd(_G, "DR", "Restaura as configurações gravadas", "DR", FAMILIA),
    Cmd(_G, "DF", "Volta aos padrões de fábrica (pede confirmação)", "DF", FAMILIA),
    # ---- serial
    Cmd(_S, "@(baud,0,F)", "Configura a porta serial do host", "@(9600,0,F)", CONFIRMADO),
    Cmd(_S, "V", "Versão do firmware", "V", FAMILIA),
    # ---- GPM
    Cmd(_GPM, "GL / GO / GA", "Latitude / longitude / altitude da própria unidade", "GL", CONFIRMADO),
    Cmd(_GPM, "GLLA", "Latitude, longitude e altitude juntas", "GLLA-23.2,-45.9,600", CONFIRMADO),
    Cmd(_GPM, "GR / GP / GY", "Roll / pitch / yaw da unidade (graus)", "GY20", CONFIRMADO),
    Cmd(_GPM, "GRPY", "Roll, pitch e yaw juntos", "GRPY-1.2,3.2,50", CONFIRMADO),
    Cmd(_GPM, "GCP", "Offset de pitch da câmera/payload", "GCP10.3", CONFIRMADO),
    Cmd(_GPM, "GG", "Aponta para lat,lon,alt (ou landmark pelo índice). Sem valor: lê o último", "GG1", CONFIRMADO),
    Cmd(_GPM, "GGD", "Distância (m) até o ponto apontado ou até lat,lon,alt", "GGD", CONFIRMADO),
    Cmd(_GPM, "GM / GMN", "Lista os landmarks / quantidade", "GM", CONFIRMADO),
    Cmd(_GPM, "GMA", "Salva um landmark: nome,lat,lon,alt", "GMATORRE,-23.2,-45.9,610", CONFIRMADO),
    Cmd(_GPM, "GMD / GMC", "Apaga o último (ou o do índice) / apaga todos os landmarks", "GMD2", CONFIRMADO),
]


def first_token(cmd: Cmd) -> str:
    """O que vai para o campo Teclado ao escolher um comando: o exemplo inteiro
    se for um único comando, senão o primeiro."""
    return cmd.exemplo.split()[0]

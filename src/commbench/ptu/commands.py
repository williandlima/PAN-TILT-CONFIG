"""Lista de comandos ASCII do PTU-D300E mostrada em Ajuda.

Fonte: docs/PROTOCOL.md do PAN-TILT-SIMULATOR, que registra a proveniência de
cada comando, e o procedimento PTC do operador (RPS/RTS, feito com o Docklight
numa unidade com firmware v3.5.0). Cada comando diz de onde veio (coluna
Fonte), para o operador saber em que confiar.

Não acrescente comando sem fonte. Um comando errado na Ajuda vira um comando
errado digitado no equipamento real.
"""

from dataclasses import dataclass

# Só entram comandos com fonte. Pedido do operador: na Ajuda, somente os
# oficiais — os de nomenclatura da família sem confirmação (PA, PL, PB, PM, PH,
# WP, DR, V, HP/HT) e os de semântica adotada do Commander (RE/RP/RT/RD, RQ)
# ficaram de fora de propósito. Volte a incluí-los só com a página do manual.
MANUAL = "Manual FLIR (foto da página)"
PTC = "Procedimento PTC (unidade real)"
DRIVER = "Driver que opera o PTU real"
PROD = "Configuração de produção (engenharia do produto)"

FONTES = {
    MANUAL: "E-Series Pan-Tilt Command Reference Manual, cap. 17, conferido em fotos das páginas",
    PTC: "procedimento PTC executado com o Docklight numa unidade com firmware v3.5.0",
    DRIVER: "aparece literalmente em drivers que comandam o PTU real (FLIR-PTU-Python, flir_pantilt_d46)",
    PROD: "sequência de configuração de produção informada pela engenharia (DF › DS › RPS › RTS › DS › R)",
}


@dataclass(frozen=True)
class Cmd:
    grupo: str
    comando: str
    descricao: str
    exemplo: str
    fonte: str


_P = "Posição"
_V = "Velocidade"
_L = "Limites de curso"
_R = "Reset"
_M = "Modos e configuração"
_G = "Gravação"
_S = "Serial e informações"
_GPM = "Geo Pointing Module (opcional)"

COMANDOS: list[Cmd] = [
    # ---- posição
    Cmd(_P, "PP / TP", "Posição absoluta em contagens. Sem valor: lê a posição atual", "PP1500  TP-300  PP", DRIVER),
    Cmd(_P, "PO / TO", "Deslocamento relativo de posição. Sem valor: lê a posição alvo", "PO100  TO-50", DRIVER),
    Cmd(_P, "B", "Move os dois eixos num só comando: pan, tilt, vel. pan, vel. tilt", "B1000,-500,800,800", DRIVER),
    Cmd(_P, "A", "Aguarda o fim do movimento antes de responder", "A", DRIVER),
    Cmd(_P, "H", "Para os dois eixos (halt)", "H", DRIVER),
    Cmd(_P, "I / S", "Execução imediata / escrava (com S, os movimentos só partem no A)", "S", DRIVER),
    Cmd(_P, "PR / TR", "Resolução em segundos de arco por contagem (só leitura)", "PR", DRIVER),
    # ---- velocidade
    Cmd(_V, "PS / TS", "Velocidade desejada (contagens/s). Sem valor: lê", "PS1000  TS", DRIVER),
    Cmd(_V, "PD / TD", "Ajuste relativo de velocidade. Sem valor: lê a velocidade instantânea", "PD100", DRIVER),
    Cmd(_V, "PU / TU", "Limite superior de velocidade", "PU2000", DRIVER),
    # ---- limites
    Cmd(_L, "PN / TN", "Lê o limite mínimo de curso em vigor", "PN", DRIVER),
    Cmd(_L, "PX / TX", "Lê o limite máximo de curso em vigor", "PX", DRIVER),
    Cmd(_L, "PNU / TNU", "Limite mínimo de usuário. Sem valor: lê", "PNU-5000", DRIVER),
    Cmd(_L, "PXU / TXU", "Limite máximo de usuário. Sem valor: lê", "PXU5000", DRIVER),
    Cmd(_L, "L / LE / LU / LD", "Lê o modo de limite / usa limites de fábrica / de usuário / desliga os limites", "LU", DRIVER),
    # ---- reset
    Cmd(_R, "R", "Executa o reset: os eixos vão até os limites. Resposta !T!T!P!P*", "R", DRIVER),
    Cmd(_R, "RPS / RTS", "Velocidade de reset do pan / do tilt. Sem valor: lê", "RPS500  RTS", PTC),
    # ---- modos
    Cmd(_M, "C / CI / CV", "Lê o modo / modo posição / modo velocidade contínua", "CI", DRIVER),
    Cmd(_M, "F / FT / FV", "Lê o feedback / resposta tersa / verbosa", "FV", DRIVER),
    Cmd(_M, "E / EE / ED", "Lê o eco / liga / desliga o eco", "EE", DRIVER),
    Cmd(_M, "M / ME / MD", "Lê / liga / desliga o modo monitor (varredura automática)", "MD", DRIVER),
    # ---- gravação
    Cmd(_G, "DS", "Grava como padrão TODOS os parâmetros em vigor (pede confirmação)", "DS", PTC),
    Cmd(_G, "DF", "Restaura a configuração de fábrica (pede confirmação). Grave com DS", "DF", PROD),
    # ---- serial
    Cmd(_S, "@(baud,0,F)", "Configura a porta serial do host", "@(9600,0,F)", DRIVER),
    # ---- GPM
    Cmd(_GPM, "GL / GO / GA", "Latitude / longitude / altitude da própria unidade", "GL", MANUAL),
    Cmd(_GPM, "GLLA", "Latitude, longitude e altitude juntas", "GLLA-23.2,-45.9,600", MANUAL),
    Cmd(_GPM, "GR / GP / GY", "Roll / pitch / yaw da unidade (graus)", "GY20", MANUAL),
    Cmd(_GPM, "GRPY", "Roll, pitch e yaw juntos", "GRPY-1.2,3.2,50", MANUAL),
    Cmd(_GPM, "GCP", "Offset de pitch da câmera/payload", "GCP10.3", MANUAL),
    Cmd(_GPM, "GG", "Aponta para lat,lon,alt (ou landmark pelo índice). Sem valor: lê o último", "GG1", MANUAL),
    Cmd(_GPM, "GGD", "Distância (m) até o ponto apontado ou até lat,lon,alt", "GGD", MANUAL),
    Cmd(_GPM, "GM / GMN", "Lista os landmarks / quantidade", "GM", MANUAL),
    Cmd(_GPM, "GMA", "Salva um landmark: nome,lat,lon,alt", "GMATORRE,-23.2,-45.9,610", MANUAL),
    Cmd(_GPM, "GMD / GMC", "Apaga o último (ou o do índice) / apaga todos os landmarks", "GMD2", MANUAL),
]


def first_token(cmd: Cmd) -> str:
    """O que vai para o campo Teclado ao escolher um comando: o exemplo inteiro
    se for um único comando, senão o primeiro."""
    return cmd.exemplo.split()[0]

# SPDX-License-Identifier: MPL-2.0
"""Short help displayed alongside built-in FAUJA keywords."""

from .keyword_locales import CODES


def _read(rows, codes=CODES):
    result = {}
    for row in rows.strip().splitlines():
        key, *translations = row.split("|")
        if key in result:
            raise ValueError(f"Duplicate help row {key}")
        result[key] = tuple(zip(codes, translations, strict=True))
    return result


MAP_HELP = _read("""
GEO.CHERCHER|Rechercher des lieux ou des données géographiques|Find places or geographic data
SNCF|Consulter les données ferroviaires de la SNCF|Look up SNCF rail data
ITINERAIRE|Calculer un itinéraire entre plusieurs points|Calculate a route between multiple points
CARTE|Afficher une carte et gérer ses couches|Display a map and manage its layers
GEO.IMPORTER|Importer des données au format GeoJSON|Import GeoJSON data
CHOISIR|Sélectionner un résultat par son numéro|Select a result by number
INSPECTER|Consulter les détails d’un résultat géographique|View the details of a geographic result
GEO.OUVRIR|Ouvrir un jeu de données géographiques|Open a geographic dataset
TELECHARGER|Télécharger les données sélectionnées|Download the selected data
EXPORTER|Enregistrer les résultats géographiques dans un fichier|Save geographic results to a file
AUTOUR|Rechercher dans un rayon donné autour d’un point|Search within a specified radius of a point
PROXIMITE|Repérer les éléments à proximité|Find nearby features
CROISER|Croiser deux sources de données géographiques|Match records from two geographic data sources
GEO.COMPTER|Compter les résultats par groupe|Count results by group
ISOCHRONE|Calculer la zone accessible dans un temps donné|Calculate the area reachable within a given time
PRECACHER|Mettre les données de la carte en cache pour les réutiliser|Cache map data for later use
SUIVRE|Suivre un itinéraire sur la carte|Follow a route on the map
SURVOLER|Survoler un itinéraire à l’altitude choisie|Fly over a route at the selected altitude
""", ("FR", "EN"))


SUMMARIES = _read("""
SOFTHUB.RUN|Inicia una aplicación de SoftHUB.|SoftHUBのアプリを起動します。|Start een SoftHUB-toepassing.|Startar ett program i SoftHUB.
SOFTHUB.LIST|Enumera recursos de SoftHUB por categoría.|SoftHUBの項目を分類別に一覧表示します。|Toon SoftHUB-bronnen per categorie.|Listar resurser i SoftHUB efter kategori.
SOFTHUB.COMMAND|Ejecuta una acción de SoftHUB exportada desde Modux.|Moduxから書き出したSoftHUBの操作を実行します。|Voer een uit Modux geëxporteerde SoftHUB-actie uit.|Kör en SoftHUB-åtgärd som exporterats från Modux.
MODUX.COMMAND|Repite un comando local exportado desde Modux.|Moduxから書き出したローカルコマンドを再実行します。|Herhaal een lokale opdracht uit Modux.|Upprepar ett lokalt kommando från Modux.
MIGRATE_SCRIPT|Revisa la migración sin sobrescribir el script original.|元のスクリプトを上書きせずに移行結果を確認します。|Bekijk de migratie zonder het origineel te overschrijven.|Förhandsvisar migreringen utan att skriva över originalet.
TEST_SCRIPT|Valida el script sin ejecutar sus comandos.|コマンドを実行せずにスクリプトを検証します。|Controleer een script zonder de opdrachten uit te voeren.|Kontrollerar skriptet utan att köra kommandona.
PROFILE_SCRIPT|Ejecuta el script y mide el tiempo de cada operación.|スクリプトを実行し、処理時間を計測します。|Voer een script uit en meet de uitvoeringstijden.|Kör skriptet och mäter hur lång tid varje steg tar.
OPTIMIZE_SCRIPT|Reutiliza cálculos puros repetidos tras verificarlos con Lean.|Leanで検証してから重複する純粋な計算をまとめます。|Hergebruik zuivere berekeningen na verificatie met Lean.|Återanvänder rena beräkningar efter kontroll med Lean.
CERTIFY_SCRIPT|Verifica con Lean si una regla implica otra.|あるルールから別のルールが導けるかをLeanで検証します。|Controleer met Lean of de ene regel uit de andere volgt.|Kontrollerar med Lean om en regel följer av en annan.
UPPER|Convierte el texto a mayúsculas.|英字などを大文字に変換します。|Zet tekst om in hoofdletters.|Gör om text till stora bokstäver.
LOWER|Convierte el texto a minúsculas.|英字などを小文字に変換します。|Zet tekst om in kleine letters.|Gör om text till små bokstäver.
CAPITALIZE|Pone en mayúscula la primera letra.|先頭の文字を大文字にします。|Maak van de eerste letter een hoofdletter.|Gör första bokstaven stor.
WORDCOUNT|Cuenta las palabras del texto.|文中の単語を数えます。|Tel de woorden in een tekst.|Räknar orden i en text.
CHATGPT|Envía texto a ChatGPT.|テキストをChatGPTに送信します。|Stuur tekst naar ChatGPT.|Skickar text till ChatGPT.
IDENTIFIER|Identifica un elemento con una función autorizada.|許可された機能で対象を識別します。|Herken een item met een toegestane functie.|Identifierar ett objekt med en tillåten funktion.
DISPLAY|Muestra un texto o el resultado de una operación.|テキストや処理結果を表示します。|Toon tekst of het resultaat van een bewerking.|Visar text eller ett resultat.
SEARCH|Busca archivos y filtra los resultados.|ファイルを検索して結果を絞り込みます。|Zoek bestanden en filter de resultaten.|Söker efter filer och filtrerar resultaten.
REGEX|Busca coincidencias con una expresión regular.|正規表現に一致する文字列を探します。|Zoek met een reguliere expressie in tekst.|Söker i text med ett reguljärt uttryck.
IMAGE|Busca imágenes.|画像を検索します。|Zoek afbeeldingen.|Söker efter bilder.
PYTHON|Filtra las imágenes con una función local de Python.|ローカルのPython関数で画像を絞り込みます。|Filter afbeeldingen met een lokale Python-functie.|Filtrerar bilder med en lokal Python-funktion.
VIDEO|Busca vídeos.|動画を検索します。|Zoek video’s.|Söker efter videor.
DOCUMENT|Busca documentos.|文書を検索します。|Zoek documenten.|Söker efter dokument.
SELECT|Filtra una lista de archivos.|ファイル一覧を絞り込みます。|Filter een lijst met bestanden.|Filtrerar en lista med filer.
IF|Elige el script que se ejecuta según una condición.|条件に応じて実行するスクリプトを選びます。|Kies welk script wordt uitgevoerd op basis van een voorwaarde.|Väljer vilket skript som ska köras utifrån ett villkor.
SET|Define un alias o una función.|別名または関数を定義します。|Definieer een alias of functie.|Definierar ett alias eller en funktion.
CONFIGURE|Elige el entorno de Python para las siguientes importaciones.|以降のインポートに使うPython環境を選びます。|Kies de Python-omgeving voor de volgende imports.|Väljer Python-miljö för efterföljande importer.
IMPORT|Importa funciones y clases locales de Python.|ローカルのPython関数やクラスを読み込みます。|Importeer lokale functies en klassen uit Python.|Importerar lokala Python-funktioner och klasser.
FILE|Describe un archivo.|ファイルの情報を指定します。|Beschrijf een bestand.|Beskriver en fil.
RETURN|Lee una propiedad del resultado seleccionado.|選択した結果からプロパティを読み取ります。|Lees een eigenschap van het gekozen resultaat.|Läser en egenskap hos det valda resultatet.
TEXT|Define un texto.|テキストを定義します。|Definieer tekst.|Anger en text.
CONCATENATE|Une varios textos.|複数の文字列をつなげます。|Voeg teksten samen.|Sammanfogar flera texter.
CONCATENATE_WAV|Une archivos WAV con audio PCM.|PCM形式のWAVファイルを連結します。|Voeg WAV-bestanden met PCM-audio samen.|Sammanfogar WAV-filer med PCM-ljud.
SUM|Suma los números de una lista.|リスト内の数値を合計します。|Tel de getallen in een lijst op.|Summerar talen i en lista.
AVG|Calcula la media aritmética.|算術平均を求めます。|Bereken het rekenkundig gemiddelde.|Beräknar det aritmetiska medelvärdet.
MIN|Devuelve el número más pequeño.|最小の数値を返します。|Geef het kleinste getal terug.|Returnerar det minsta talet.
MAX|Devuelve el número más grande.|最大の数値を返します。|Geef het grootste getal terug.|Returnerar det största talet.
ZIP|Crea un archivo ZIP.|ZIPファイルを作成します。|Maak een ZIP-archief.|Skapar ett ZIP-arkiv.
UNZIP|Extrae los archivos de un ZIP.|ZIPファイルを展開します。|Pak een ZIP-archief uit.|Packar upp ett ZIP-arkiv.
COMPRESS|Comprime un archivo con gzip.|gzipでファイルを圧縮します。|Comprimeer een bestand met gzip.|Komprimerar en fil med gzip.
DECOMPRESS|Descomprime un archivo gzip.|gzipファイルを解凍します。|Pak een gzip-bestand uit.|Packar upp en gzip-fil.
LEN|Mide la longitud de un texto o de una lista.|文字列の長さやリストの要素数を求めます。|Meet de lengte van tekst of een lijst.|Mäter längden på en text eller en lista.
WRITE|Crea un archivo de texto UTF-8 sin sobrescribir otro archivo.|既存のファイルを上書きせずにUTF-8のテキストを保存します。|Maak een UTF-8-bestand zonder een bestaand bestand te overschrijven.|Skapar en UTF-8-fil utan att skriva över befintliga filer.
TRIER_EXTRAITS|Abre el organizador de clips de vídeo.|動画のクリップ整理画面を開きます。|Open het venster om videofragmenten te sorteren.|Öppnar verktyget för sortering av videoklipp.
CONVERTIR_VOIX|Sintetiza o convierte el audio con las voces elegidas.|選択した声で音声を合成または変換します。|Maak audio of zet audio om met de gekozen stemmen.|Skapar eller omvandlar ljud med de valda rösterna.
EXTRAIRE_VOIX|Extrae los fragmentos de una voz.|対象の声の区間を抽出します。|Haal fragmenten van een stem uit de opname.|Tar ut avsnitt med en viss röst.
CLONER|Crea una voz a partir de una muestra WAV.|WAVサンプルから声を作成します。|Maak een stem op basis van een WAV-fragment.|Skapar en röst från ett WAV-prov.
AMELIORER_VOIX|Compara muestras de voz.|声のサンプルを比較します。|Vergelijk stemfragmenten.|Jämför röstprov.
AMELIORER_VOIX_AUTO|Compara los archivos de audio de una carpeta.|フォルダー内の音声ファイルを比較します。|Vergelijk de audiobestanden in een map.|Jämför ljudfilerna i en mapp.
COMPARER_VOIX|Enumera las frases que faltan para una voz.|指定した声で未準備のフレーズを一覧表示します。|Toon welke zinnen nog ontbreken voor een stem.|Visar vilka fraser som återstår för en röst.
EXPORTER_VOIX|Exporta un banco de voces portátil.|持ち運び可能な音声ライブラリーを書き出します。|Exporteer een overdraagbare stemmenbank.|Exporterar en flyttbar röstbank.
LIST_AUDIO_PHRASES|Enumera las frases del catálogo de audio.|音声カタログのフレーズを一覧表示します。|Toon de zinnen uit de audiocatalogus.|Listar fraserna i ljudkatalogen.
LECTURE|Lee texto en voz alta o prepara archivos WAV.|テキストの読み上げやWAVファイルの作成を行います。|Lees tekst voor of maak WAV-bestanden.|Läser upp text eller skapar WAV-filer.
CREATE|Crea un texto o una imagen con las opciones del formato.|種類に応じた設定でテキストや画像を作成します。|Maak tekst of een afbeelding met de bijbehorende opties.|Skapar text eller en bild med val för rätt format.
MOVE|Mueve un archivo o carpeta sin sobrescribir el destino.|ファイルやフォルダーを上書きせずに移動します。|Verplaats een bestand of map zonder het doel te overschrijven.|Flyttar en fil eller mapp utan att skriva över målet.
DELETE|Elimina un archivo normal.|通常ファイルを削除します。|Verwijder een gewoon bestand.|Tar bort en vanlig fil.
WAIT|Espera el tiempo indicado en segundos. Puedes cancelar la espera.|指定した秒数だけ待ちます。途中で中止できます。|Wacht het opgegeven aantal seconden. Je kunt dit annuleren.|Väntar angivet antal sekunder. Väntan kan avbrytas.
TIMER|Inicia un temporizador.|時間の計測を開始します。|Start een timer.|Startar en timer.
FIN_TIMER|Detiene un temporizador y devuelve el tiempo transcurrido.|計測を終了し、経過時間を返します。|Stop een timer en geef de verstreken tijd terug.|Stoppar timern och returnerar tiden som har gått.
LOOP|Repite un bloque de instrucciones.|処理のまとまりを繰り返します。|Herhaal een blok opdrachten.|Upprepar ett block med kommandon.
OPEN|Abre un archivo.|ファイルを開きます。|Open een bestand.|Öppnar en fil.
READ|Lee un archivo de texto.|テキストファイルを読み込みます。|Lees een tekstbestand.|Läser en textfil.
LOADIMAGE|Carga una imagen.|画像を読み込みます。|Laad een afbeelding.|Laddar en bild.
MODIFY|Edita texto o una imagen y guarda el resultado.|テキストや画像を編集して保存します。|Bewerk tekst of een afbeelding en sla het resultaat op.|Ändrar text eller en bild och sparar resultatet.
EXECUTE|Ejecuta un archivo.|ファイルを実行します。|Voer een bestand uit.|Kör en fil.
CONTENT|Representa el contenido de un archivo.|ファイルの内容を表します。|Geef de inhoud van een bestand aan.|Anger innehållet i en fil.
CONVERT|Palabra clave antigua sin implementación.|旧バージョンの未実装キーワードです。|Oud trefwoord zonder implementatie.|Äldre nyckelord utan implementering.
RESEAU.PING|Mide la latencia y la pérdida de paquetes.|遅延とパケット損失を計測します。|Meet vertraging en pakketverlies.|Mäter fördröjning och paketförlust.
RESEAU.TRACEROUTE|Muestra los saltos de una ruta de red.|通信経路の各ホップを表示します。|Toon de stappen van een netwerkroute.|Visar hoppen längs en nätverksrutt.
RESEAU.IPCONFIG|Consulta la configuración de las interfaces de red.|ネットワーク設定を確認します。|Lees de instellingen van netwerkinterfaces.|Visar nätverkskortens inställningar.
RESEAU.NETSTAT|Enumera las conexiones y los puertos locales.|ローカル接続とポートを一覧表示します。|Toon lokale verbindingen en poorten.|Visar lokala anslutningar och portar.
RESEAU.DNS|Resuelve un nombre o una dirección.|名前またはアドレスを解決します。|Zoek een naam of adres op via DNS.|Slår upp ett namn eller en adress.
RESEAU.ROUTES|Consulta la tabla de rutas.|経路表を確認します。|Lees de routeringstabel.|Visar routningstabellen.
RESEAU.TEST_PORT|Comprueba una conexión TCP.|TCP接続を確認します。|Controleer een TCP-verbinding.|Kontrollerar en TCP-anslutning.
RESEAU.SCAN_PORTS|Comprueba los puertos TCP indicados.|指定したTCPポートを確認します。|Controleer de opgegeven TCP-poorten.|Kontrollerar angivna TCP-portar.
RESEAU.VPN_LISTER|Enumera los perfiles VPN.|VPNプロファイルを一覧表示します。|Toon de VPN-profielen.|Listar VPN-profiler.
RESEAU.VPN_ETAT|Consulta el estado de un perfil VPN.|VPNプロファイルの状態を確認します。|Bekijk de status van een VPN-profiel.|Visar status för en VPN-profil.
RESEAU.VPN_CONNECTER|Conecta un perfil VPN.|VPNに接続します。|Maak verbinding met een VPN-profiel.|Ansluter en VPN-profil.
RESEAU.VPN_DECONNECTER|Desconecta un perfil VPN.|VPNを切断します。|Verbreek de VPN-verbinding.|Kopplar från en VPN-profil.
RESEAU.CAPTURER|Registra el tráfico de la interfaz elegida.|選択したインターフェースの通信を記録します。|Neem het verkeer op de gekozen interface op.|Registrerar trafik på det valda gränssnittet.
RESEAU.ANALYSER_CAPTURE|Analiza una captura de red guardada.|保存された通信記録を解析します。|Analyseer een opgeslagen netwerkopname.|Analyserar en sparad nätverksinspelning.
RESEAU.HTTP_TEST|Comprueba la respuesta HTTP.|HTTP応答を確認します。|Controleer het HTTP-antwoord.|Kontrollerar HTTP-svaret.
RESEAU.TLS_CERTIFICAT|Verifica el certificado de un servidor.|サーバー証明書を確認します。|Controleer een servercertificaat.|Kontrollerar ett servercertifikat.
RESEAU.VOISINS|Consulta la caché de vecinos.|近隣端末のキャッシュを確認します。|Lees de cache van naburige apparaten.|Visar cachen för nätverksgrannar.
RESEAU.FTP.CONNECTER|Abre una sesión FTP o FTPS.|FTPまたはFTPSのセッションを開始します。|Open een FTP- of FTPS-sessie.|Öppnar en FTP- eller FTPS-session.
RESEAU.FTP.ETAT|Consulta el estado de la sesión FTP.|FTPセッションの状態を確認します。|Bekijk de status van de FTP-sessie.|Visar FTP-sessionens status.
RESEAU.FTP.DECONNECTER|Cierra una sesión FTP.|FTPセッションを終了します。|Sluit een FTP-sessie.|Avslutar en FTP-session.
RESEAU.FTP.LISTER|Muestra el contenido de una carpeta FTP.|FTPフォルダーの内容を一覧表示します。|Toon de inhoud van een FTP-map.|Visar innehållet i en FTP-mapp.
RESEAU.FTP.TELECHARGER|Descarga un archivo por FTP.|FTPでファイルをダウンロードします。|Download een bestand via FTP.|Hämtar en fil via FTP.
RESEAU.FTP.ENVOYER|Sube un archivo por FTP.|FTPでファイルを送信します。|Upload een bestand via FTP.|Skickar en fil via FTP.
RESEAU.FTP.CREER_DOSSIER|Crea una carpeta FTP.|FTPフォルダーを作成します。|Maak een FTP-map.|Skapar en FTP-mapp.
RESEAU.FTP.RENOMMER|Cambia el nombre de una ruta FTP.|FTP上のパス名を変更します。|Wijzig de naam van een FTP-pad.|Byter namn på en FTP-sökväg.
RESEAU.FTP.SUPPRIMER|Elimina un archivo o una carpeta vacía por FTP.|FTP上のファイルまたは空のフォルダーを削除します。|Verwijder via FTP een bestand of lege map.|Tar bort en fil eller tom mapp via FTP.
GEO.CHERCHER|Busca lugares o datos geográficos.|場所や地理データを検索します。|Zoek plaatsen of geografische gegevens.|Söker efter platser eller geografiska data.
SNCF|Consulta los datos ferroviarios de SNCF.|SNCFの鉄道データを調べます。|Raadpleeg spoorweggegevens van de SNCF.|Hämtar järnvägsdata från SNCF.
ITINERAIRE|Calcula una ruta entre varios puntos.|地点を結ぶ経路を計算します。|Bereken een route tussen locaties.|Beräknar en rutt mellan platser.
CARTE|Muestra un mapa y gestiona sus capas.|地図を表示してレイヤーを管理します。|Toon een kaart en beheer de lagen.|Visar en karta och hanterar dess lager.
GEO.IMPORTER|Importa datos GeoJSON.|GeoJSONデータを読み込みます。|Importeer GeoJSON-gegevens.|Importerar GeoJSON-data.
CHOISIR|Elige un resultado por su número.|番号を指定して結果を選びます。|Kies een resultaat op nummer.|Väljer ett resultat efter nummer.
INSPECTER|Consulta los detalles de un resultado geográfico.|地理情報の詳細を確認します。|Bekijk de details van een geografisch resultaat.|Visar detaljer om ett geografiskt resultat.
GEO.OUVRIR|Abre un conjunto de datos geográficos.|地理データセットを開きます。|Open een geografische gegevensset.|Öppnar en geografisk datamängd.
TELECHARGER|Descarga los datos seleccionados.|選択したデータをダウンロードします。|Download de geselecteerde gegevens.|Hämtar valda data.
EXPORTER|Guarda los resultados geográficos en un archivo.|地理情報の結果をファイルに保存します。|Sla geografische resultaten op in een bestand.|Sparar geografiska resultat i en fil.
AUTOUR|Busca dentro de un radio alrededor de un punto.|指定した地点から半径内を検索します。|Zoek binnen een straal rond een punt.|Söker inom en radie runt en punkt.
PROXIMITE|Localiza elementos cercanos.|近くの対象を探します。|Zoek objecten in de buurt.|Letar efter objekt i närheten.
CROISER|Cruza dos fuentes de datos geográficos.|二つの地理データを照合します。|Combineer twee geografische gegevensbronnen.|Jämför två geografiska datakällor.
GEO.COMPTER|Cuenta resultados por grupo.|グループごとに結果を集計します。|Tel de resultaten per groep.|Räknar resultaten per grupp.
ISOCHRONE|Calcula la zona accesible en un tiempo dado.|指定した時間内に到達できる範囲を求めます。|Bereken welk gebied binnen een bepaalde tijd bereikbaar is.|Beräknar området som kan nås på en viss tid.
PRECACHER|Guarda datos del mapa en la caché para usarlos después.|地図データを先にキャッシュします。|Sla kaartgegevens vooraf op in de cache.|Lagrar kartdata i förväg i cachen.
SUIVRE|Sigue un recorrido en el mapa.|地図上の移動経路を追跡します。|Volg een route op de kaart.|Följer en rutt på kartan.
SURVOLER|Sobrevuela un recorrido a la altura elegida.|指定した高度で経路の上空を飛行します。|Vlieg op de gekozen hoogte over een route.|Flyger över en rutt på vald höjd.
DEDUIRE|Evalúa una regla o decisión a petición.|ルールや決定を必要な時に評価します。|Evalueer een regel of beslissing op verzoek.|Utvärderar en regel eller ett beslut på begäran.
EXPLIQUER|Muestra los hechos y las reglas que justifican el resultado.|結果の根拠となった事実とルールを表示します。|Toon de feiten en regels achter een resultaat.|Visar vilka fakta och regler som ledde till resultatet.
ARBITRAGE|Indica cómo resolver una decisión ambigua.|曖昧な決定の解決方法を指定します。|Geef aan hoe een onduidelijke beslissing wordt afgehandeld.|Anger hur ett tvetydigt beslut ska hanteras.
ASSOCIATION|Vincula fuentes de datos según un criterio.|条件に基づいて入力元を関連付けます。|Koppel bronnen op basis van een criterium.|Kopplar samman källor utifrån ett kriterium.
CONNAISSANCES|Declara fuentes y sus alias.|入力元とその別名を宣言します。|Definieer bronnen en hun aliassen.|Deklarerar källor och deras alias.
DECISION|Agrupa candidatos para elegir uno o varios.|候補をまとめて一つ以上を選択できるようにします。|Groepeer kandidaten om er een of meer te kiezen.|Grupperar kandidater för ett eller flera val.
MOTEUR_REGLES|Configura la evaluación de las reglas.|ルールの評価方法を設定します。|Stel in hoe regels worden geëvalueerd.|Anger hur regler utvärderas.
QUAND|Describe la acción solicitada cuando se cumple una regla.|ルールが成立した時の処理を指定します。|Beschrijf de actie die hoort bij een geldige regel.|Beskriver åtgärden när en regel är uppfylld.
REGLE|Declara una condición con nombre para evaluarla después.|後で評価する条件に名前を付けます。|Geef een voorwaarde een naam om die later te toetsen.|Namnger ett villkor för senare utvärdering.
MICRO|Graba sonido con el micrófono.|マイクの音声を録音します。|Neem geluid op met de microfoon.|Spelar in ljud med mikrofonen.
EXTRAIRE|Extrae rostros o recorta una persona en una foto.|写真から顔や人物を切り抜きます。|Haal gezichten uit een foto of snijd een persoon uit.|Tar ut ansikten eller frilägger en person i ett foto.
""")


FIELDS = _read("""
TARGET|Application à ouvrir|Application to open|Aplicación que se va a abrir|起動するアプリ|Te starten toepassing|Program som ska startas
OBJECT|Catégorie de ressources|Resource category|Categoría de recursos|項目の分類|Categorie van bronnen|Resurskategori
FILTER|Termes pour affiner la recherche|Terms to narrow the search|Términos para acotar la búsqueda|検索を絞り込む語句|Zoektermen om op te filteren|Sökord för filtrering
SOURCE|Données ou chemin en entrée|Input data or path|Datos o ruta de entrada|入力するデータまたはパス|Invoergegevens of bronpad|Indata eller sökväg till källan
SIGNATURE|Empreinte des signatures exportées|Fingerprint of the exported signatures|Huella de las firmas exportadas|書き出した署名の識別情報|Vingerafdruk van geëxporteerde handtekeningen|Fingeravtryck för exporterade signaturer
RETURN|Mode de restitution ou de sauvegarde du résultat|How to return or store the result|Cómo devolver o guardar el resultado|結果の返却・保存方法|Manier om het resultaat terug te geven of te bewaren|Hur resultatet returneras eller sparas
MODE|Mode de traitement|Processing mode|Modo de procesamiento|処理方法|Verwerkingswijze|Bearbetningsläge
AS|Nom à donner au résultat pour le réutiliser|Name to use when referring to the result|Nombre para reutilizar el resultado|結果を再利用するための名前|Naam om het resultaat opnieuw te gebruiken|Namn för att återanvända resultatet
FOLDER|Chemin du dossier|Folder path|Ruta de la carpeta|フォルダーのパス|Pad naar de map|Sökväg till mappen
FILEPATH|Chemin du fichier|File path|Ruta del archivo|ファイルのパス|Pad naar het bestand|Sökväg till filen
TEXT|Texte à traiter|Text to process|Texto que se va a procesar|処理する文字列|Te verwerken tekst|Text att bearbeta
TYPE|Type de donnée ou d’opération|Data or operation type|Tipo de dato u operación|データや処理の種類|Soort gegevens of bewerking|Typ av data eller åtgärd
REFERENCE|Fichier ou média de référence|Reference file or media|Archivo o medio de referencia|参照するファイルやメディア|Referentiebestand of -medium|Referensfil eller mediekälla
FILE|Fichier auquel appliquer l’opération|File to apply the operation to|Archivo al que se aplica la operación|処理の対象となるファイル|Bestand voor deze bewerking|Fil som åtgärden gäller
VISIBLE_TIMESTAMP|Instant visible dans la vidéo au format HH:MM:SS|Time shown in the video in HH:MM:SS format|Instante visible en el vídeo, HH:MM:SS|動画内の時刻（時:分:秒）|Tijdstip in de video, UU:MM:SS|Tidpunkt i videon, TT:MM:SS
INDEX|Position de gauche à droite, à partir de 1|Position from left to right, starting at 1|Posición a partir de 1, de izquierda a derecha|左から数えた番号（1から）|Positie van links naar rechts, vanaf 1|Position från vänster, med början på 1
SAVE|Fichier où enregistrer la référence|File in which to save the reference|Archivo donde guardar la referencia|参照情報を保存するファイル|Bestand voor de referentie|Fil att spara referensen i
PORTRAIT|Utiliser le mode portrait|Use portrait mode|Usar el modo de retrato|ポートレートモードを使う|Portretmodus gebruiken|Använd porträttläge
PRECHARGER|Préparer le modèle avant l’analyse|Prepare the model before analysis|Preparar el modelo antes del análisis|解析前にモデルを読み込む|Model vooraf laden|Ladda modellen före analysen
RECURSIVE|Inclure les sous-dossiers|Include subfolders|Incluir subcarpetas|サブフォルダーも対象にする|Ook submappen doorzoeken|Ta med undermappar
FAST|Utiliser le mode rapide|Use fast mode|Usar el modo rápido|高速モードを使う|Snelle modus gebruiken|Använd snabbläget
EXT|Extension des fichiers à conserver|File extension to keep|Extensión de archivo que se debe conservar|残すファイル拡張子|Te behouden bestandsextensie|Filändelse att behålla
FILENAME|Nom du fichier|File name|Nombre del archivo|ファイルの名前|Naam van het bestand|Filens namn
EQUALS|Valeur exactement égale à celle indiquée|Matches the specified value exactly|Coincide exactamente con el valor indicado|指定した値と等しい|Gelijk aan de opgegeven waarde|Lika med angivet värde
NOT_EQUALS|Valeur différente de celle indiquée|Differs from the specified value|Es distinto del valor indicado|指定した値と異なる|Ongelijk aan de opgegeven waarde|Skilt från angivet värde
GREATER_THAN|Valeur strictement supérieure au seuil|Greater than the specified threshold|Mayor que el límite indicado|指定した値より大きい|Groter dan de grenswaarde|Större än gränsvärdet
GREATER_OR_EQUAL|Valeur supérieure ou égale au seuil|Greater than or equal to the threshold|Mayor o igual que el límite|指定した値以上|Groter dan of gelijk aan de grenswaarde|Större än eller lika med gränsvärdet
LESS_THAN|Valeur strictement inférieure au seuil|Less than the specified threshold|Menor que el límite indicado|指定した値より小さい|Kleiner dan de grenswaarde|Mindre än gränsvärdet
LESS_OR_EQUAL|Valeur inférieure ou égale au seuil|Less than or equal to the threshold|Menor o igual que el límite|指定した値以下|Kleiner dan of gelijk aan de grenswaarde|Mindre än eller lika med gränsvärdet
STARTSWITH|Texte attendu au début|Required text at the beginning|Texto que debe aparecer al principio|先頭で一致させる文字列|Tekst die aan het begin moet staan|Text som ska stå först
REGEX|Filtrer à l’aide d’une expression régulière|Filter using a regular expression|Filtrar con una expresión regular|正規表現で絞り込む|Filter op een reguliere expressie|Filtrera med ett reguljärt uttryck
PATTERN|Motif nommé ou expression régulière|Named pattern or regular expression|Patrón con nombre o expresión regular|パターン名または正規表現|Patroonnaam of reguliere expressie|Mönsternamn eller reguljärt uttryck
ENDSWITH|Texte attendu à la fin|Required text at the end|Texto que debe aparecer al final|末尾で一致させる文字列|Tekst die aan het einde moet staan|Text som ska stå sist
CONTAINS|Texte dont la présence est requise|Text that must be present|Texto que debe estar presente|含める文字列|Tekst die moet voorkomen|Text som måste ingå
MATCHES|Motif à rechercher|Pattern to match|Patrón que debe coincidir|一致させるパターン|Patroon waaraan de tekst moet voldoen|Mönster som ska matchas
NAME|Nom à utiliser dans le script|Name to use in the script|Nombre que se usará en el script|スクリプト内で使う名前|Naam voor gebruik in het script|Namn att använda i skriptet
SIZE|Taille du fichier|File size|Tamaño del archivo|ファイルの大きさ|Grootte van het bestand|Filens storlek
CREATED_AT|Date et heure de création|Creation date and time|Fecha y hora de creación|作成した日時|Datum en tijd van aanmaak|Datum och tid då filen skapades
CODE|Code ou déclaration Python|Python code or declaration|Código o declaración de Python|Pythonコードや宣言|Python-code of declaratie|Python-kod eller deklaration
DOCSTRING|Documentation de la déclaration|Documentation of the declaration|Documentación de la declaración|宣言の説明文|Documentatie van de declaratie|Dokumentation för deklarationen
RETURN_TYPE|Type de la valeur renvoyée|Type of the return value|Tipo del valor devuelto|返す値の型|Type van de teruggegeven waarde|Typ av värde som returneras
ARG|Argument de la fonction|Function argument|Argumento de la función|関数に渡す引数|Argument van de functie|Argument till funktionen
ARG_TYPE|Type de l’argument|Argument type|Tipo del argumento|引数のデータ型|Type van het argument|Argumentets datatyp
METHOD|Méthode à utiliser|Method to use|Método que se va a usar|使用するメソッド|Te gebruiken methode|Metod som ska användas
DESTINATION|Chemin ou dossier de destination|Destination path or folder|Ruta o carpeta de destino|保存先のパスまたはフォルダー|Doelpad of doelmap|Målsökväg eller målmapp
NUDENET|Analyser les images fixes ou les images d’une vidéo avec NudeNet|Analyze images or video frames with NudeNet|Analizar imágenes o fotogramas con NudeNet|NudeNetで画像やフレームを解析する|Analyseer beelden of videoframes met NudeNet|Analysera bilder eller bildrutor med NudeNet
CLASS|Classe ou ensemble de classes à rechercher|Class or set of classes to find|Clase o conjunto de clases que se buscan|検索するクラスまたはクラスの組み合わせ|Gezochte klasse of combinatie van klassen|Klass eller kombination av klasser att söka efter
BLUR_MATCHES|Flouter les zones détectées|Blur detected regions|Difuminar las zonas detectadas|検出した部分をぼかす|Vervaag de gevonden gebieden|Gör de upptäckta områdena suddiga
WHERE|Conditions à remplir pour conserver les résultats|Conditions for keeping results|Condiciones para conservar resultados|結果を残すための条件|Voorwaarden om resultaten te behouden|Villkor för att behålla resultat
TEST|Condition à évaluer|Condition to evaluate|Condición que se debe evaluar|判定する条件|Te toetsen voorwaarde|Villkor som ska utvärderas
FIELD|Propriété à comparer|Property to compare|Propiedad que se va a comparar|比較するプロパティ|Te vergelijken eigenschap|Egenskap att jämföra
FIELDS|Propriétés et conditions de comparaison|Properties and comparison conditions|Propiedades y condiciones de comparación|比較するプロパティと条件|Eigenschappen en vergelijkingen|Egenskaper och jämförelser
VALUE|Valeur ou variable à tester|Value or variable to test|Valor o variable que se va a probar|判定する値または変数|Te toetsen waarde of variabele|Värde eller variabel att testa
ALL|Toutes les conditions doivent être remplies|All conditions must hold|Deben cumplirse todas las condiciones|すべての条件を満たす|Alle voorwaarden moeten kloppen|Alla villkor måste vara uppfyllda
ANY|Au moins une condition doit être remplie|At least one condition must hold|Debe cumplirse al menos una condición|少なくとも一つの条件を満たす|Ten minste één voorwaarde moet kloppen|Minst ett villkor måste vara uppfyllt
NOT|Inverse le résultat de la condition|Reverses the result of the condition|Invierte el resultado de la condición|条件の結果を反転する|Keer de voorwaarde om|Vänd på villkorets resultat
SITE|Adresse HTTP ou HTTPS de la page|HTTP or HTTPS address of the page|Dirección HTTP o HTTPS de la página|ページのHTTPまたはHTTPSアドレス|HTTP- of HTTPS-adres van de pagina|Sidans HTTP- eller HTTPS-adress
DIMENSIONS|Dimensions de l’image|Image dimensions|Dimensiones de la imagen|画像の寸法|Afmetingen van de afbeelding|Bildens mått
WIDTH|Largeur en pixels|Width in pixels|Ancho en píxeles|幅（ピクセル）|Breedte in pixels|Bredd i pixlar
HEIGHT|Hauteur en pixels|Height in pixels|Alto en píxeles|高さ（ピクセル）|Hoogte in pixels|Höjd i pixlar
PIXEL_COUNT|Nombre total de pixels|Total pixel count|Número total de píxeles|画素の総数|Totaal aantal pixels|Totalt antal pixlar
SCRIPT|Fichier local contenant un script de confiance|Trusted local script file|Archivo de script local de confianza|信頼できるローカルスクリプト|Vertrouwd lokaal script|Betrott lokalt skript
FUNCTION|Fonction à importer ou à appeler|Function to import or call|Función que se va a importar o llamar|読み込む、または呼び出す関数|Te importeren of aan te roepen functie|Funktion att importera eller anropa
ENVIRONMENT|Dossier de l’environnement virtuel Python|Python virtual environment folder|Carpeta del entorno virtual de Python|Python仮想環境のフォルダー|Map van de virtuele Python-omgeving|Mapp för den virtuella Python-miljön
DURATION|Durée en secondes|Duration in seconds|Duración en segundos|時間（秒）|Duur in seconden|Varaktighet i sekunder
INTERVAL|Nombre de secondes entre deux analyses|Seconds between analyses|Segundos entre dos análisis|解析の間隔（秒）|Seconden tussen twee analyses|Sekunder mellan två analyser
THEN|Script à exécuter si la condition est vraie|Script to run when the condition is true|Script que se ejecuta si se cumple la condición|条件を満たす時に実行するスクリプト|Script bij een ware voorwaarde|Skript när villkoret är uppfyllt
ELSE|Script facultatif à exécuter si la condition est fausse|Optional script to run when the condition is false|Script opcional si la condición es falsa|条件を満たさない時のスクリプト（任意）|Optioneel script als de voorwaarde niet klopt|Valfritt skript om villkoret inte är uppfyllt
BASED_ON|Commande d’origine de l’alias|Original command for the alias|Comando original del alias|別名の元になるコマンド|Oorspronkelijke opdracht van de alias|Ursprungligt kommando för aliaset
SUMMARY|Description courte affichée dans les suggestions|Short description shown in suggestions|Descripción breve para las sugerencias|入力候補に表示する短い説明|Korte beschrijving voor suggesties|Kort beskrivning i förslagen
ALIASES_FR|Autres noms en français|Alternative names in French|Nombres alternativos en francés|フランス語の別名|Franse aliassen|Franska alias
ALIASES_EN|Autres noms en anglais|Alternative names in English|Nombres alternativos en inglés|英語の別名|Engelse aliassen|Engelska alias
HIDDEN|Valeurs fixées lors de la définition de l’alias|Values fixed when the alias is defined|Valores fijados al definir el alias|定義で固定する値|Waarden die in de alias vastliggen|Värden som låses i aliaset
FILLABLE|Paramètres modifiables lors de l’appel de l’alias|Parameters you can change when calling the alias|Parámetros que se pueden modificar al llamar al alias|呼び出し時に変更できる項目|Bij de aanroep aanpasbare parameters|Parametrar som kan ändras vid anrop
ARGS|Arguments de la déclaration|Declaration arguments|Argumentos de la declaración|宣言の引数|Argumenten van de declaratie|Deklarationens argument
PARAMETERS|Paramètres de la fonction|Function parameters|Parámetros de la función|関数のパラメーター|Parameters van de functie|Funktionens parametrar
BODY|Instructions à exécuter à chaque appel|Instructions to run on each call|Instrucciones que se ejecutan en cada llamada|呼び出すたびに実行する処理|Opdrachten bij iedere aanroep|Kommandon som körs vid varje anrop
MODULE|Module Python à importer|Python module to import|Módulo de Python que se va a importar|読み込むPythonモジュール|Te importeren Python-module|Python-modul att importera
METHODS|Méthodes à rendre accessibles|Methods to expose|Métodos que se van a exponer|公開するメソッド|Beschikbaar te maken methoden|Metoder som ska göras tillgängliga
LIST|Liste ordonnée de valeurs|Ordered list of values|Lista ordenada de valores|順序のある値のリスト|Geordende lijst met waarden|Ordnad lista med värden
ORIENTATION|Orientation des éléments|Orientation of the items|Orientación de los elementos|項目を並べる向き|Richting van de onderdelen|Delarnas riktning
TEXT1|Premier texte|First text|Primer texto|一つ目の文字列|Eerste tekst|Första texten
TEXT2|Deuxième texte|Second text|Segundo texto|二つ目の文字列|Tweede tekst|Andra texten
TEXT3|Troisième texte|Third text|Tercer texto|三つ目の文字列|Derde tekst|Tredje texten
GESTION_GUILLEMETS|Traitement des guillemets dans le résultat|How to handle quotation marks in the result|Tratamiento de las comillas en el resultado|結果の引用符の扱い|Aanhalingstekens in het resultaat verwerken|Hantering av citattecken i resultatet
SEPARATEUR|Texte à placer entre les éléments|Text to insert between items|Texto que se coloca entre los elementos|項目の間に入れる文字列|Tekst tussen de onderdelen|Text mellan delarna
URL|Adresse de la ressource|Resource address|Dirección del recurso|リソースのURL|Adres van de bron|Resursens adress
TYPE_SOURCE|Type de la source, si connu|Input type, if known|Tipo de entrada, si se conoce|入力の種類（任意）|Type invoer, indien bekend|Typ av indata, om känd
VOIX|Voix à utiliser, séparées par des virgules|Voices to use, separated by commas|Voces que se deben usar, separadas por comas|使用する声をカンマで区切って指定|Te gebruiken stemmen, gescheiden door komma’s|Röster att använda, åtskilda med kommatecken
SORTIE|Fichier WAV ou dossier de sortie|Output WAV file or folder|Archivo WAV o carpeta de salida|出力するWAVファイルまたはフォルダー|WAV-bestand of uitvoermap|WAV-fil eller utdatamapp
AUDIO|Fichier WAV ou MP3 à analyser|WAV or MP3 file to analyze|Archivo WAV o MP3 que se va a analizar|解析するWAVまたはMP3ファイル|Te analyseren WAV- of MP3-bestand|WAV- eller MP3-fil att analysera
ECHANTILLON|Échantillon WAV de référence|Reference WAV sample|Muestra WAV de referencia|参照用のWAVサンプル|WAV-fragment als referentie|WAV-prov som referens
NOM_VOIX|Nom sous lequel enregistrer la voix|Name to save the voice under|Nombre para guardar la voz|保存する声の名前|Naam om de stem op te slaan|Namn på rösten som sparas
EXTRAITS|Extraits audio à comparer|Audio clips to compare|Fragmentos de audio para comparar|比較する音声クリップ|Te vergelijken audiofragmenten|Ljudklipp att jämföra
ORIGINAL|Fichier MP3 ou WAV d’origine|Original MP3 or WAV file|Archivo MP3 o WAV original|元のMP3またはWAVファイル|Oorspronkelijk MP3- of WAV-bestand|Ursprunglig MP3- eller WAV-fil
ESSAIS|Nombre d’essais, strictement supérieur à zéro|Number of attempts, greater than zero|Número de intentos, mayor que cero|試行回数（1以上）|Aantal pogingen, minimaal één|Antal försök, minst ett
ETAT|État de préparation des phrases|Phrase preparation status|Estado de preparación de las frases|フレーズの準備状況|Verwerkingsstatus van de zinnen|Frasernas beredningsstatus
LISTER_PHRASES|Phrases à inclure dans la liste|Phrases to include in the list|Frases que se deben incluir en la lista|一覧に含めるフレーズ|Zinnen om op te nemen in de lijst|Fraser att ta med i listan
TEXTE_A_LIRE|Texte ou fichier à lire à voix haute|Text or file to read aloud|Texto o archivo que se leerá en voz alta|読み上げるテキストまたはファイル|Tekst of bestand om voor te lezen|Text eller fil att läsa upp
COUVERTURE|Étendue de la préparation des voix|Scope of voice preparation|Alcance de la preparación de voces|音声を準備する範囲|Bereik van de stemvoorbereiding|Omfattning för röstförberedelse
PHRASES|Liste des phrases en entrée|List of input phrases|Lista de frases de entrada|入力するフレーズの一覧|Lijst met ingevoerde zinnen|Lista över inmatade fraser
EXAGGERATION|Intensité de l’expression vocale|How expressive the voice should be|Intensidad expresiva de la voz|声の抑揚の強さ|Sterkte van de stemexpressie|Styrkan på röstens uttryck
CFG_WEIGHT|Poids du réglage CFG|Weight of the CFG setting|Peso del ajuste CFG|CFGの重み|Gewicht van de CFG-instelling|Vikt för CFG-inställningen
LIMIT|Nombre maximal de résultats|Maximum number of results|Número máximo de resultados|結果の最大件数|Maximumaantal resultaten|Högsta antal resultat
ACTION|Opérations à appliquer dans l’ordre indiqué|Operations to apply in order|Operaciones que se aplican en orden|順番に適用する処理|Bewerkingen in de opgegeven volgorde|Åtgärder i angiven ordning
BLUR|Appliquer un flou gaussien|Apply a Gaussian blur|Aplicar desenfoque gaussiano|ガウスぼかしをかける|Gaussiaanse vervaging toepassen|Använd gaussisk oskärpa
RADIUS|Rayon du flou|Blur radius|Radio del desenfoque|ぼかしの半径|Straal van de vervaging|Oskärpans radie
RESIZE|Nouvelles dimensions en largeur et en hauteur|New width and height|Nuevas dimensiones, ancho y alto|変更後の幅と高さ|Nieuwe breedte en hoogte|Ny bredd och höjd
CONVERT|Changer d’espace colorimétrique|Change the color space|Cambiar el espacio de color|色空間を変換する|Kleurruimte omzetten|Ändra färgrymd
LANDMARKS|Calque de points de repère|Landmark layer|Capa de puntos de referencia|特徴点のレイヤー|Laag met herkenningspunten|Lager med referenspunkter
REPLACE|Texte qui remplacera les correspondances|Text to replace the matches with|Texto con el que sustituir las coincidencias|置き換え後の文字列|Vervangende tekst|Text att ersätta träffarna med
FIND|Texte à rechercher|Text to find|Texto que se debe buscar|検索する文字列|Te zoeken tekst|Text att söka efter
GRAYSCALE|Convertir l’image en niveaux de gris|Convert the image to grayscale|Convertir la imagen a tonos de gris|画像をグレースケールにする|Zet het beeld om in grijstinten|Gör om bilden till gråskala
EDGE|Faire ressortir les contours de l’image|Highlight edges in the image|Resaltar los bordes de la imagen|画像の輪郭を強調する|Benadruk randen in de afbeelding|Framhäv konturer i bilden
ROTATE|Faire pivoter l’image|Rotate the image|Girar la imagen|画像を回転する|Draai de afbeelding|Rotera bilden
ANNOTATE|Ajouter une annotation à l’image|Add an annotation to the image|Añadir una anotación a la imagen|画像に注釈を追加する|Voeg een notitie aan de afbeelding toe|Lägg till en anteckning i bilden
SET|Définir une valeur|Set a value|Fijar un valor|値を設定する|Stel een waarde in|Ange ett värde
APPEND|Ajouter à la fin du contenu|Append to the existing content|Añadir al final del contenido|内容の末尾に追加する|Voeg aan het einde toe|Lägg till sist i innehållet
EXTRACT_AUDIO|Extraire la piste audio d’une vidéo|Extract the audio track from a video|Extraer la pista de audio de un vídeo|動画の音声トラックを取り出す|Haal het geluidsspoor uit een video|Ta ut ljudspåret ur en video
COLOR|Couleur de fond|Background color|Color de fondo|背景の色|Achtergrondkleur|Bakgrundsfärg
ANGLE|Angle en degrés|Angle in degrees|Ángulo en grados|角度（度）|Hoek in graden|Vinkel i grader
ANNOTATION|Données de l’annotation au format JSON|Annotation data in JSON format|Datos de la anotación en JSON|注釈のJSONデータ|Annotatiegegevens in JSON|Anteckningsdata i JSON
ELEMENT_NAME|Nom de l’élément courant de la boucle|Name of the current loop item|Nombre del elemento actual del bucle|繰り返し内で現在の要素を示す名前|Naam van het huidige element in de lus|Namn på aktuellt element i loopen
LOOP_START|Début du bloc à répéter|Start of the block to repeat|Inicio del bloque que se repetirá|繰り返す処理の開始位置|Begin van het te herhalen blok|Början på blocket som upprepas
LOOP_END|Fin du bloc répété|End of the repeated block|Final del bloque repetido|繰り返す処理の終了位置|Einde van het herhaalde blok|Slutet på det upprepade blocket
ENCODING|Encodage du fichier texte|Text file encoding|Codificación del archivo de texto|テキストファイルの文字コード|Tekencodering van het bestand|Textfilens teckenkodning
HOTE|Nom ou adresse de l’ordinateur|Host name or address|Nombre o dirección del equipo|ホスト名またはアドレス|Naam of adres van de host|Värdens namn eller adress
NOMBRE|Nombre de requêtes|Number of requests|Número de solicitudes|要求を送る回数|Aantal aanvragen|Antal förfrågningar
DELAI|Temps d’attente maximal en secondes|Maximum wait time in seconds|Tiempo máximo de espera en segundos|待ち時間の上限（秒）|Maximale wachttijd in seconden|Längsta väntetid i sekunder
INTERVALLE|Nombre de secondes entre deux mesures|Seconds between measurements|Segundos entre dos mediciones|計測の間隔（秒）|Seconden tussen metingen|Sekunder mellan mätningarna
FAMILLE|Famille d’adresses IP|IP address family|Familia de direcciones IP|IPアドレスの種類|Familie van IP-adressen|Familj av IP-adresser
AFFICHER_DANS|Emplacement où afficher le résultat|Where to display the result|Dónde mostrar el resultado|結果の表示先|Waar het resultaat wordt weergegeven|Var resultatet ska visas
SAUTS_MAX|Nombre maximal de sauts|Maximum number of hops|Número máximo de saltos|ホップ数の上限|Maximaal aantal sprongen|Högsta antal hopp
ESSAIS_PAR_SAUT|Nombre d’essais par saut|Number of attempts per hop|Número de intentos por salto|各ホップの試行回数|Pogingen per sprong|Antal försök per hopp
RESOUDRE_NOMS|Afficher les noms des ordinateurs|Display host names|Mostrar los nombres de los equipos|ホスト名を解決して表示する|Hostnamen opzoeken|Slå upp värdnamn
INTERFACE|Interface réseau sélectionnée|Selected network interface|Interfaz de red seleccionada|対象のネットワークインターフェース|Gekozen netwerkinterface|Valt nätverksgränssnitt
INCLURE_INACTIVES|Inclure les interfaces inactives|Include inactive interfaces|Incluir las interfaces inactivas|無効なインターフェースも含める|Ook inactieve interfaces tonen|Ta med inaktiva gränssnitt
PROTOCOLE|Protocole réseau|Network protocol|Protocolo de red|ネットワークプロトコル|Netwerkprotocol|Nätverksprotokoll
PORT_LOCAL|Numéro du port local|Local port number|Número del puerto local|ローカルポート番号|Lokaal poortnummer|Lokalt portnummer
PROCESSUS|Processus auquel appliquer le filtre|Process to filter|Proceso al que se aplica el filtro|絞り込むプロセス|Proces om op te filteren|Process att filtrera på
NOM|Nom à rechercher|Name to look up|Nombre que se quiere consultar|照会する名前|Op te zoeken naam|Namn att slå upp
SERVEUR|Adresse du serveur|Server address|Dirección del servidor|サーバーのアドレス|Adres van de server|Serverns adress
PORT|Numéro de port|Port number|Número de puerto|ポート番号|Poortnummer|Portnummer
PORTS|Liste des ports indiqués|List of specified ports|Lista de puertos indicados|指定するポートの一覧|Lijst met opgegeven poorten|Lista över angivna portar
FOURNISSEUR|Fournisseur de données ou de service|Data or service provider|Proveedor de datos o de servicio|データやサービスの提供元|Leverancier van de gegevens of dienst|Leverantör av data eller tjänst
PROFIL|Nom du profil enregistré|Saved profile name|Nombre del perfil guardado|保存したプロファイル名|Naam van het opgeslagen profiel|Namn på den sparade profilen
FILTRE|Critère de sélection des données|Criterion for filtering the data|Criterio para acotar los datos|対象を絞り込む条件|Criterium voor het filteren van gegevens|Villkor för att begränsa data
DUREE|Durée en secondes|Duration in seconds|Duración en segundos|所要時間（秒）|Duur in seconden|Tid i sekunder
TAILLE_MAX_MIO|Taille maximale en Mio|Maximum size in MiB|Tamaño máximo en MiB|最大サイズ（MiB）|Maximale grootte in MiB|Maximal storlek i MiB
AFFICHER|Afficher l’élément indiqué|Show the specified item|Mostrar el elemento indicado|指定した項目を表示する|Toon het gekozen onderdeel|Visa den angivna delen
LISTER|Lister les éléments disponibles|List available items|Enumerar los elementos disponibles|利用できる項目を一覧表示する|Toon de beschikbare onderdelen|Lista tillgängliga objekt
TERMINER|Terminer l’opération en cours|End the current operation|Finalizar la operación actual|現在の処理を終了する|Beëindig de huidige bewerking|Avsluta den aktuella åtgärden
ECRIRE_SQLITE|Enregistrer le résultat dans SQLite|Save the result in SQLite|Guardar el resultado en SQLite|結果をSQLiteに保存する|Sla het resultaat op in SQLite|Spara resultatet i SQLite
GARDER_PCAP|Conserver le fichier PCAP d’origine|Keep the original PCAP file|Conservar el archivo PCAP original|元のPCAPファイルを保持する|Bewaar het originele PCAP-bestand|Behåll den ursprungliga PCAP-filen
FICHIER|Chemin du fichier local|Local file path|Ruta del archivo local|ローカルファイルのパス|Pad naar het lokale bestand|Sökväg till den lokala filen
VUE|Vue à afficher|View to display|Vista que se va a mostrar|表示するビュー|Te tonen weergave|Vy att visa
LIMITE|Nombre maximal d’éléments|Maximum number of items|Número máximo de elementos|件数の上限|Maximaal aantal items|Högsta antal objekt
METHODE|Méthode de la requête HTTP|HTTP request method|Método de la solicitud HTTP|HTTPリクエストのメソッド|Methode van het HTTP-verzoek|Metod för HTTP-anropet
STATUT_ATTENDU|Code d’état HTTP attendu|Expected HTTP status code|Código de estado HTTP esperado|期待するHTTPステータスコード|Verwachte HTTP-statuscode|Förväntad HTTP-statuskod
SUIVRE_REDIRECTIONS|Suivre les redirections HTTP|Follow HTTP redirects|Seguir las redirecciones HTTP|HTTPリダイレクトをたどる|Volg HTTP-omleidingen|Följ HTTP-omdirigeringar
NOM_SERVEUR|Nom du serveur|Server name|Nombre del servidor|サーバーの名前|Naam van de server|Serverns namn
IP|Adresse IP ou nom du serveur|IP address or server name|Dirección IP o nombre del servidor|IPアドレスまたはサーバー名|IP-adres of servernaam|IP-adress eller servernamn
SESSION|Nom de la session|Session name|Nombre de la sesión|セッションの名前|Naam van de sessie|Sessionens namn
DISTANT|Chemin sur le serveur distant|Path on the remote server|Ruta del servidor remoto|リモート側のパス|Pad op de externe server|Sökväg på fjärrservern
LOCAL|Chemin sur cet ordinateur|Path on this computer|Ruta en este equipo|この端末上のパス|Pad op deze computer|Sökväg på den här datorn
ECRASER|Autoriser le remplacement du fichier existant|Allow the existing file to be overwritten|Permitir la sustitución del archivo existente|既存ファイルの上書きを許可する|Overschrijven van het bestand toestaan|Tillåt att den befintliga filen skrivs över
NOUVEAU_CHEMIN|Nouvel emplacement ou nouveau nom|New location or name|Nueva ubicación o nombre|新しい保存先または名前|Nieuwe locatie of naam|Ny plats eller nytt namn
LIEU|Nom du lieu ou coordonnées|Place name or coordinates|Nombre de lugar o coordenadas|地名または座標|Plaatsnaam of coördinaten|Ortnamn eller koordinater
LATITUDE|Latitude du point|Latitude of the point|Latitud del punto|地点の緯度|Breedtegraad van de locatie|Punktens latitud
LONGITUDE|Longitude du point|Longitude of the point|Longitud del punto|地点の経度|Lengtegraad van de locatie|Punktens longitud
AUTOUR|Centre de la zone de recherche|Center of the search area|Centro de la búsqueda|検索の中心地点|Middelpunt van de zoekopdracht|Sökningens mittpunkt
RAYON|Distance maximale en mètres ou kilomètres|Maximum distance in meters or kilometers|Distancia máxima en metros o kilómetros|最大距離（mまたはkm）|Maximale afstand in meter of kilometer|Största avstånd i meter eller kilometer
DATA|Données ou jeu de données à consulter|Data or dataset to look up|Datos o conjunto que se va a consultar|照会するデータセット|Te raadplegen gegevensset|Datamängd att söka i
SUJET|Thème des données recherchées|Topic of the data to find|Tema de los datos buscados|検索するデータの主題|Onderwerp van de gezochte gegevens|Ämne för sökningen
VILLE|Nom de la ville|City name|Nombre de la ciudad|都市の名前|Naam van de stad|Stadens namn
FORMAT|Format des données|Data format|Formato de los datos|データの形式|Gegevensformaat|Dataformat
DEPARTEMENT|Département géographique|Administrative department|Departamento geográfico|対象とする県|Geografisch departement|Geografiskt departement
REGION|Région géographique|Geographic region|Región geográfica|対象地域|Geografische regio|Geografisk region
ANNEE|Année de référence|Reference year|Año de referencia|対象年|Referentiejaar|Referensår
PAGE|Numéro de la page de résultats|Results page number|Número de página de los resultados|結果のページ番号|Paginanummer van de resultaten|Sidnummer i resultatet
PRODUCTEUR|Organisme qui publie les données|Organization publishing the data|Organización que publica los datos|データの公開元|Organisatie die de gegevens publiceert|Organisation som publicerar uppgifterna
LICENCE|Licence des données|Data license|Licencia de los datos|データのライセンス|Licentie van de gegevens|Licens för uppgifterna
TAG|Étiquette pour filtrer les données|Tag to filter the data by|Etiqueta para filtrar los datos|絞り込み用のタグ|Label om op te filteren|Tagg att filtrera på
AVIONS|Aéronefs présents dans la zone|Aircraft in the area|Aeronaves dentro de la zona|範囲内の航空機|Vliegtuigen binnen het gebied|Flygplan i området
METEO|Conditions météorologiques locales|Local weather conditions|Condiciones meteorológicas locales|指定した場所の天気|Plaatselijk weer|Lokalt väder
POLLUTION|Données sur la qualité de l’air|Air quality data|Datos sobre la calidad del aire|大気の状態に関するデータ|Gegevens over de luchtkwaliteit|Uppgifter om luftkvalitet
NAVIRES|Navires présents dans la zone|Vessels in the area|Buques dentro de la zona|範囲内の船舶|Schepen in het gebied|Fartyg i området
TRAFIC|Informations sur le trafic|Traffic information|Información sobre el tráfico|交通情報|Verkeersinformatie|Trafikinformation
ACTUALISER|Recharger les données|Reload the data|Volver a cargar los datos|データを再読み込みする|Laad de gegevens opnieuw|Läs in uppgifterna igen
CARTE|Options d’affichage de la carte|Map display options|Opciones para mostrar el mapa|地図表示の設定|Opties voor kaartweergave|Inställningar för kartvisning
ALLER|Destination vers laquelle déplacer la carte|Location to move the map to|Destino al que se desplaza el mapa|地図上の移動先|Locatie om op de kaart te tonen|Plats att gå till på kartan
ALTITUDE|Altitude de la caméra|Camera altitude|Altitud de la cámara|カメラの高度|Hoogte van de camera|Kamerans höjd
REVENIR|Revenir à la vue précédente|Return to the previous view|Regresar a la vista anterior|前の表示に戻る|Terug naar de vorige weergave|Gå tillbaka till föregående vy
COUCHES|Couches affichées sur la carte|Layers displayed on the map|Capas que se muestran en el mapa|地図に表示するレイヤー|Zichtbare kaartlagen|Lager som visas på kartan
AJOUTER|Ajouter une couche à la carte|Add a layer to the map|Añadir una capa al mapa|地図にレイヤーを追加する|Voeg een kaartlaag toe|Lägg till ett kartlager
MODELE|Modèle à appliquer|Model to apply|Modelo que se va a aplicar|適用するモデル|Toe te passen model|Modell som ska användas
COUCHE|Couche à laquelle appliquer l’opération|Layer to apply the operation to|Capa a la que se aplica la operación|処理対象のレイヤー|Laag waarop de bewerking van toepassing is|Lager som åtgärden gäller
HAUTEUR|Hauteur de l’objet|Object height|Altura del objeto|対象物の高さ|Hoogte van het object|Objektets höjd
COULEUR|Couleur de la couche|Layer color|Color de la capa|レイヤーの色|Kleur van de laag|Lagrets färg
MASQUER|Masquer temporairement une couche|Temporarily hide a layer|Ocultar una capa temporalmente|レイヤーを一時的に隠す|Verberg een laag tijdelijk|Dölj ett lager tillfälligt
ISOLER|Afficher uniquement la couche sélectionnée|Show only the selected layer|Mostrar solo la capa elegida|指定したレイヤーだけを表示する|Toon alleen de gekozen laag|Visa bara det valda lagret
RETIRER|Retirer de la carte la couche indiquée|Remove the specified layer from the map|Quitar la capa indicada del mapa|指定したレイヤーを地図から外す|Verwijder de laag van de kaart|Ta bort lagret från kartan
VIDER|Vider le contenu de la carte|Clear the map|Vaciar el contenido del mapa|地図の内容を消去する|Maak de kaart leeg|Töm kartans innehåll
OPACITE|Opacité de la couche|Layer opacity|Opacidad de la capa|レイヤーの不透明度|Dekking van de laag|Lagrets opacitet
CACHE|Utilisation du cache|Cache usage|Uso de la memoria caché|キャッシュの使用設定|Gebruik van de cache|Användning av cache
PRECACHER|Mettre en cache les données de la zone|Cache data for the area|Guardar los datos de la zona en caché|範囲内のデータを先に保存する|Gebiedsgegevens vooraf opslaan|Lagra områdesdata i förväg
PERMANENT|Conserver les données d’une session à l’autre|Keep data between sessions|Conservar los datos entre sesiones|セッション終了後もデータを保持する|Gegevens tussen sessies bewaren|Behåll data mellan sessioner
SURVOLER|Survol de l’itinéraire|Fly over the route|Vista aérea del recorrido|経路を上空から表示する|Luchtweergave van de route|Översiktsvy över rutten
VITESSE|Vitesse de déplacement|Travel speed|Velocidad del desplazamiento|移動速度|Verplaatsingssnelheid|Rörelsehastighet
LISTE|Éléments du catalogue à lister|Catalog items to list|Elementos del catálogo que se deben enumerar|一覧に含めるカタログ項目|Te tonen catalogusitems|Katalogposter som ska visas
STRUCTURE|Champs disponibles dans le jeu de données|Fields available in the dataset|Campos disponibles en el conjunto de datos|データセットに含まれる項目|Beschikbare velden in de gegevensset|Tillgängliga fält i datamängden
CHAMP|Nom du champ du catalogue|Catalog field name|Nombre del campo del catálogo|カタログの項目名|Naam van het catalogusveld|Namn på katalogfältet
JEU|Nom du jeu de données|Dataset name|Nombre del conjunto de datos|データセット名|Naam van de gegevensset|Namn på datamängden
RECHERCHE|Texte à rechercher dans le catalogue|Text to find in the catalog|Texto que se debe buscar en el catálogo|カタログで探す文字列|Zoektekst voor de catalogus|Söktext för katalogen
LIGNE|Ligne ferroviaire|Railway line|Línea de ferrocarril|鉄道路線|Spoorlijn|Järnvägslinje
UIC|Code UIC de la gare|Station UIC code|Código UIC de la estación|駅のUICコード|UIC-code van het station|Stationens UIC-kod
NUMERO|Numéro de l’élément choisi|Number of the selected item|Número del elemento elegido|選択した項目の番号|Nummer van het gekozen item|Nummer på det valda objektet
SEGMENT|Tronçon sélectionné|Selected segment|Tramo seleccionado|対象区間|Gekozen trajectdeel|Vald delsträcka
MOTIF|Séquence ou identifiant du motif|Pattern sequence or identifier|Secuencia o identificador del patrón|パターンの並びまたは識別子|Reeks of identificatie van het patroon|Mönsterföljd eller identifierare
EXACT|Exiger une correspondance exacte|Require an exact match|Exigir una coincidencia exacta|完全一致を要求する|Alleen exacte overeenkomsten|Kräv exakt träff
DE|Point de départ|Starting point|Punto de partida|出発する地点|Vertrekpunt|Startpunkt
A|Point d’arrivée|Destination|Punto de llegada|到着する地点|Bestemming van de route|Slutpunkt
VIA|Point intermédiaire de l’itinéraire|Waypoint along the route|Punto intermedio del recorrido|途中で通る地点|Tussenpunt van de route|Mellanpunkt på rutten
PROXIMITE|Recherche à proximité de l’itinéraire|Search near the route|Búsqueda cerca del recorrido|経路沿いを検索する|Zoek langs de route|Sök nära rutten
EVITER|Options d’itinéraire à éviter|Route options to avoid|Opciones de ruta que se deben evitar|避ける経路の条件|Te vermijden routeopties|Ruttval att undvika
OPTION|Option de calcul de l’itinéraire|Route calculation option|Opción de cálculo de ruta|経路計算の設定|Optie voor routeberekening|Inställning för ruttberäkning
OPTIMISER|Critère d’optimisation de l’itinéraire|Criterion for optimizing the route|Criterio para optimizar la ruta|経路を最適化する基準|Criterium voor routeoptimalisatie|Villkor för ruttoptimering
ALTERNATIVES|Itinéraires alternatifs à calculer|Alternative routes to calculate|Rutas alternativas que se deben calcular|計算する代替経路|Alternatieve routes om te berekenen|Alternativa rutter att beräkna
HEURE|Heure de référence|Reference time|Hora de referencia|基準時刻|Referentietijd|Referenstid
RETOUR|Revenir à la vue précédente de la carte|Return to the previous map view|Volver a la vista anterior del mapa|地図の前の表示に戻る|Ga naar de vorige kaartweergave|Gå tillbaka till föregående kartvy
GEOJSON|Données géographiques au format GeoJSON|Geographic data in GeoJSON format|Datos geográficos en formato GeoJSON|GeoJSON形式の地理データ|Geografische gegevens als GeoJSON|Geografiska data i GeoJSON-format
AVEC|Seconde source à croiser avec la première|Second data source to match against the first|Segunda fuente para cruzar datos|照合する二つ目の入力元|Tweede gegevensbron om te combineren|Andra datakälla för jämförelsen
ZONE|Zone géographique sélectionnée|Selected geographic area|Zona geográfica seleccionada|選択した範囲|Gekozen geografisch gebied|Valt geografiskt område
PAR|Champ de regroupement des résultats|Field to group results by|Campo de agrupación de los resultados|集計の単位となる項目|Veld om resultaten op te groeperen|Fält att gruppera resultaten efter
FAITS|Faits à utiliser pour évaluer une règle|Facts to use when evaluating a rule|Hechos para evaluar una regla|ルールの評価に使う事実|Feiten om een regel te toetsen|Fakta för att utvärdera en regel
CORPS|Mesures de la posture du corps|Body posture measurements|Medidas de la postura corporal|身体姿勢の測定値|Metingen van de lichaamshouding|Mått för kroppsställning
ANGLE_GENOU_GAUCHE|Angle du genou gauche|Left knee angle|Ángulo de la rodilla izquierda|左膝の角度|Hoek van de linkerknie|Vinkel på vänster knä
TEMPS|Instant de l’observation|Observation time|Instante de la observación|観測時刻|Tijdstip van de waarneming|Tidpunkt för observationen
PISTE|Identifiant de la piste observée|Identifier of the observed track|Identificador de la pista observada|観測対象のトラック識別子|Identificatie van het waargenomen spoor|Identifierare för observerat spår
RAPPORT|Chemin du rapport d’observation|Path to the observation report|Ruta del informe de observación|観測レポートのパス|Pad naar het waarnemingsrapport|Sökväg till observationsrapporten
OWNER|Propriétaire de la déclaration|Owner of the declaration|Propietario de la declaración|宣言の所有者|Eigenaar van de declaratie|Deklarationens ägare
LIFETIME|Durée de validité de la déclaration|How long the declaration remains valid|Tiempo de validez de la declaración|宣言の有効期間|Geldigheidsduur van de definitie|Hur länge deklarationen gäller
CONTEXT|Contexte d’évaluation|Evaluation context|Contexto de evaluación|評価する状況|Context van de evaluatie|Sammanhang för utvärdering
VERSION_RULE|Version de la règle|Rule version|Versión de la regla|ルールのバージョン|Versie van de regel|Regelns version
VERSION_SOFTWARE|Version du logiciel|Software version|Versión del programa|ソフトウェアのバージョン|Versie van de software|Programmets version
MOTEUR|Moteur de décision sélectionné|Selected decision engine|Motor de decisión elegido|選択する決定エンジン|Gekozen beslissingsengine|Vald beslutsmotor
QUESTION|Question à résoudre|Question to answer|Pregunta que debe resolverse|判定する質問|Te beantwoorden vraag|Fråga att besvara
TRANSMETTRE|Données à transmettre|Data to send|Datos que se deben transmitir|送信するデータ|Te verzenden gegevens|Data att skicka
RESULTAT|Résultat attendu de la décision|Expected outcome of the decision|Resultado esperado de la decisión|期待する決定結果|Verwacht beslissingsresultaat|Förväntat beslutsresultat
DEFAUT|Valeur à utiliser si aucun candidat n’est retenu|Value to use if no candidate is selected|Valor si no se elige ningún candidato|候補がない場合の値|Waarde als geen kandidaat is gekozen|Värde om ingen kandidat väljs
CRITERE|Condition à remplir pour associer les données|Condition for linking the data|Condición para asociar los datos|データを関連付ける条件|Voorwaarde om gegevens te koppelen|Villkor för att koppla data
SI_AMBIGUITE|Action à effectuer si plusieurs réponses sont possibles|Action to take if several answers are possible|Acción si hay varias respuestas posibles|複数の答えがある場合の処理|Actie bij meerdere mogelijke antwoorden|Åtgärd vid flera möjliga svar
CANDIDAT|Option à évaluer|Option to evaluate|Opción que se debe evaluar|評価する候補|Te beoordelen kandidaat|Alternativ att utvärdera
EVALUATION|Moment où évaluer les règles|When to evaluate the rules|Cuándo evaluar las reglas|ルールを評価するタイミング|Wanneer de regels worden getoetst|När reglerna utvärderas
COMPILATION|Mode de compilation des règles|Rule compilation mode|Modo de compilación de las reglas|ルールのコンパイル方式|Manier om regels te compileren|Hur regler kompileras
OPTIMISATION|Stratégie d’optimisation|Optimization strategy|Estrategia de optimización|最適化の方法|Optimalisatiestrategie|Strategi för optimering
TRAITEMENT|Mode de regroupement des observations|How to group observations|Cómo agrupar las observaciones|観測結果をまとめる方法|Manier om waarnemingen te groeperen|Hur observationerna grupperas
PERFORMANCES|Mesure des temps d’évaluation|Measurement of evaluation times|Medición de los tiempos de evaluación|評価時間を計測する設定|Meting van evaluatietijden|Mätning av utvärderingstider
RACCOURCIS|Utilisation des raccourcis d’évaluation|Use of evaluation shortcuts|Uso de atajos de evaluación|判定の短絡処理|Gebruik van verkorte evaluatie|Användning av genvägar vid utvärdering
MUTUALISATION|Partager les calculs entre plusieurs règles|Share calculations across rules|Compartir cálculos entre reglas|ルール間で計算を共有する|Berekeningen tussen regels delen|Dela beräkningar mellan regler
DECISION_MAKER|Responsable de la prise de décision|Who makes the decision|Responsable de resolver la decisión|最終的な判断を担う処理|Wie de beslissing neemt|Vem som fattar beslutet
ALORS|Action à effectuer lorsque la règle est satisfaite|Action to take when the rule is satisfied|Acción solicitada al cumplirse la regla|ルール成立時に求める処理|Actie wanneer de regel geldt|Åtgärd när regeln är uppfylld
DECLENCHEMENT|Condition de déclenchement de l’action|Condition that triggers the action|Condición de activación de la acción|処理を開始する条件|Voorwaarde voor het starten van de actie|Villkor för att utlösa åtgärden
SI|Condition initiale de la règle|Initial condition of the rule|Condición inicial de la regla|ルールの最初の条件|Eerste voorwaarde van de regel|Regelns första villkor
ET|Condition qui doit également être remplie|Condition that must also be met|Condición que también debe cumplirse|同時に満たす条件|Voorwaarde die ook moet kloppen|Villkor som också måste vara uppfyllt
ET_NON|Condition qui ne doit pas être remplie|Condition that must not be met|Condición que no debe cumplirse|満たしてはならない条件|Voorwaarde die niet mag kloppen|Villkor som inte får vara uppfyllt
OU|Autre condition possible|Alternative condition|Otra condición posible|別の条件|Alternatieve voorwaarde|Alternativt villkor
CONTINU|Condition qui doit rester vraie|Condition that must remain true|Condición que debe mantenerse|継続して満たす条件|Voorwaarde die moet blijven gelden|Villkor som måste fortsätta gälla
PUIS|Étape suivante de la séquence|Next step in the sequence|Siguiente etapa de la secuencia|次の段階|Volgende stap in de reeks|Nästa steg i följden
PENDANT|Durée minimale de la condition|Minimum time the condition must hold|Duración mínima de la condición|条件を満たす最短時間|Minimale duur van de voorwaarde|Kortaste tid som villkoret ska gälla
DANS|Délai pour terminer l’étape|Time limit for completing the step|Plazo para completar la etapa|段階を完了するまでの制限時間|Tijd om de stap af te ronden|Tidsgräns för att slutföra steget
ACTIF|Indique si la règle est active|Whether the rule is active|Indica si la regla está activa|ルールの有効・無効|Of de regel actief is|Om regeln är aktiv
IDENTIFIER|Activer l’identification des personnes|Enable person identification|Activar la identificación de personas|人物の識別を有効にする|Identificatie van personen inschakelen|Aktivera identifiering av personer
ARRIERE_PLAN|Image à utiliser pour remplacer le fond|Image to use as the new background|Imagen que sustituye el fondo|背景に使う画像|Afbeelding voor de nieuwe achtergrond|Bild som ersätter bakgrunden
""", ("FR", "EN", *CODES))

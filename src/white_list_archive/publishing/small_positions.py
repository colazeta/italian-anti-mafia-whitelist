"""Approved presentation of individual residual observations in the pinned registry."""
import re


def repeated_name(row, peers, parser, *, application=False):
    code = parser._identifier(row)
    if not code or not row["registered_office"]:
        return ""
    matches = [peer for peer in peers if peer["reference_date"] == row["reference_date"]
               and peer["registered_office"] == row["registered_office"]
               and parser._identifier(peer) == code and len(peer["name"]) > 1]
    if application:
        return matches[0]["name"] if len(matches) == 1 else ""
    exact = [peer for peer in matches if all(row.get(field) and row[field] == peer.get(field)
             for field in ("observed_listing_date", "observed_expiry_date"))]
    names = {peer["name"] for peer in exact or matches}
    return names.pop() if len(names) == 1 else ""


# Verified PDF line digests, run 52163994136. Offsets refer to the frozen text.
AVELLINO_ALIGNED = {
    19: (11, 3, 8, "7d6991b5f95c90049c08c4736fc4aca176431ff08cab7cafba8a099063377ce9"),
    80: (8, 2, 2, "a029e4e1e29f4fc92ea4b842918c34fcacf695465a3105966fad47e6b1676497"),
    87: (7, 8, 4, "0728ba562c778714d001c1cdbdc87c0f1615b7e9a99c7a98f63e6f91a2f66750"),
}


def aligned_observation(key, day, ordinal):
    return key == "avellino-listed" and day == "2026-09-01" and ordinal in AVELLINO_ALIGNED


def aligned_name(row, ordinal):
    from hashlib import sha256
    start, count, ids, expected = AVELLINO_ALIGNED[ordinal]
    name = " ".join(row["name"].split()[start:start+count])
    if (row["capture_sha256"] != "9ada9195d72ba3b773448df0f0f46bab5efdd72ad7da35236bad389ad860eaf0"
            or row["source_row_ordinal"] != ordinal or len(row["identifiers"]) != ids
            or sha256(name.encode()).hexdigest() != expected):
        raise ValueError("Avellino alignment drift")
    return name


def ordinary_name(records, ordinal, parser, sources):
    row = records[ordinal-1]
    name = row["name"]
    key = row["source_key"]
    if key == "catania-applicants":
        return repeated_name(row, sources["catania-listed"], parser, application=True)
    if key == "catania-listed":
        if ordinal == 1826:
            return ""
        return name.split(" - ")[0].removesuffix(" P.IVA.")
    if key.startswith("imperia-"):
        return re.split(r" \d{11}\b|\s+(?:– )?CANCELLATA", name)[0]
    if key.startswith("napoli-"):
        return name.split(" già ")[0]
    if key == "ravenna-combined":
        return re.split(r" \d{10,12}$| VIA VICOLI ", name)[0]
    if key.startswith("avellino-"):
        if aligned_observation(key, row.get("reference_date"), ordinal):
            return aligned_name(row, ordinal)
        if len(row["identifiers"]) != 1:
            raise ValueError("Avellino composite row")
        if ordinal == 51:
            return name.split(" IN FORMA ABBREVIATA ")[1]
        return name if ordinal == 2 else ""
    if key.startswith("roma-"):
        if ordinal == 1600:
            return name.removesuffix(" ROMA")
        if ordinal == 2073:
            return name.replace(" VIA A R.L. BENZONI", " A R.L.")
        return re.sub(r" \d{5}$", "", name)
    if key == "macerata-listed":
        if name in ("", "i"):
            return repeated_name(row, records, parser)
        return name.removesuffix("\\")
    if key.startswith("bari-"):
        return re.split(r"\s*-\s*(?:\d{7,}|[A-Z]{6}\d{2})| Si attesta | Il Tribunale ", name)[0].rstrip(" -")
    if key == "pescara-listed":
        return re.split(r"\b(?:legale|amministratore)\b", name, flags=re.I)[0].rstrip(" –-")
    return name


def recover_name(records, ordinal, parser, sources=None):
    row = records[ordinal-1]
    name = row["name"]
    key = row["source_key"]
    if key == "barletta-andria-trani-listed" and ordinal == 463:
        other = records[327]
        token = parser._identifier(row)
        if (name != "o" or not token or token != parser._identifier(other)
                or other["name"] != "DAS TRASPORTI SRL"
                or any(not row[k] or row[k] != other[k] for k in (
                    "source_key", "reference_date", "observed_listing_date", "observed_expiry_date"))):
            raise ValueError("Unconfirmed repeated position")
        return other["name"]
    if key == "pordenone-provincial-applicants" and ordinal == 27:
        token = parser._identifier(row)
        matches = [r for r in sources["pordenone-provincial-listed"]
                   if token and parser._identifier(r) == token]
        if (name or len(matches) != 1 or matches[0]["reference_date"] != row["reference_date"]
                or not row["registered_office"] or row["registered_office"] != matches[0]["registered_office"]):
            raise ValueError("Unconfirmed application name")
        return matches[0]["name"]
    if key == "pordenone-provincial-listed" and ordinal == 268:
        return name.split("MONTEREALE VALCELLINA - Via ", 1)[0]
    if key == "chieti-listed":
        if ordinal in (41,368,672):
            return name.split("(",1)[0].strip()
        if ordinal == 57:
            return name.removeprefix("-")
    if key.startswith("modena-"):
        return name.removeprefix("(cid:9)").strip()
    if key == "padova-listed" and ordinal == 809:
        return name.split(" (variazione",1)[0]
    if key == "pistoia-applicants":
        token = parser._identifier(row)
        date = parser._date(row.get("application_date"))
        if not token or not date:
            raise ValueError("Unverified application")
        stamp = re.escape(".".join(reversed(date.split("-"))))
        prefix = {
            13: r"Monsummano (ETRURIA TRASPORTI) Terme \(PT\), • autotrasporti per in ",
            33: r"San Marcello • ristorazione, (PRO LOCO PITEGLIO) Piteglio \(PT\), in ",
        }[ordinal]
        suffix = {13: r" (s\.r\.l\.s\.) Viale ", 33: r" (A\.P\.S\.) Via "}[ordinal]
        match = re.match(prefix + token + (" gestione delle " if ordinal == 33 else " ") + stamp + suffix, name)
        if not match:
            raise ValueError("Unverified application boundary")
        return " ".join(match.groups())
    if key == "caltanissetta-listed" and ordinal in (179, 391):
        return name.split(" [già ", 1)[0]
    return ordinary_name(records, ordinal, parser, sources)


# Complete projected row hashes, including edition, status, dates and empty code fields.
APPROVED = {
    ("avellino-listed", "2026-09-01", 19): ("", "4394b558d48625102039add3565c98a93fbf7ac888456472251f63360ee87239"),
    ("avellino-listed", "2026-09-01", 80): ("", "6058c5bcb0f82d5c392dcf2c93fd54f26cebf758f2782a87b4143952f7de629a"),
    ("avellino-listed", "2026-09-01", 87): ("SRL", "5cd16ce49f653f326b2c0b0b6f8c00e14a9a42973255640efdaaa763fa9e62f8"),
    ("catania-applicants", "2026-11-06", 1): ("SRL", "e8170876b2bf0e399f2584e1f7d2af67cfe05feb381589a9f178d7106e4571eb"),
    ("catania-listed", "2026-11-06", 1): ("SRLS", "4a198bc79f4bb5b7553fcf203dc845a059160fffc882e158d42858ec065ea9fa"),
    ("catania-listed", "2026-11-06", 833): ("", "d019701754829e1a1b8fc15ff8eb7a2d03823cd8816fd371ddd0015d6b6cfb12"),
    ("catania-listed", "2026-11-06", 1035): ("", "e31f38571b286f59a923416f1e6ccb1d1c8389834452b763d6eb7f1707dc4d17"),
    ("catania-listed", "2026-11-06", 1198): ("SRL", "332d14e9cd2e7bd39fe5ae93b40c3c1ef7482c5a475d80016a45b5e266d4eda9"),
    ("catania-listed", "2026-11-06", 1770): ("SRL", "7560d6029049f249022de00841b50263a3d45227ccdd46603c46838a87634cd6"),
    ("catania-listed", "2026-11-06", 1803): ("SRL", "29e5eaec4109d657dbf51cc1414f31d1f8ca729a2793042bac574945ee63fe46"),
    ("catania-listed", "2026-11-06", 1826): ("", "76d7eeb75b1cd41f07042355433732309edf088a75b45e47ade027d8b4b6f867"),
    ("imperia-applicants", "2026-09-18", 16): ("SRL", "52f1ed2c13ed15398b4ce48da81538173ec9ea2a1e1946e717aaa333ce95a997"),
    ("imperia-applicants", "2026-09-18", 58): ("", "0e50412a5912314aa6ebc42eb10ce2eb605a9e0c80d353cfb92311935de74ad3"),
    ("imperia-applicants", "2026-09-18", 69): ("", "1994e64f029d69e1b438c8740a4fad7b0152bfeb8fcb90ea33eb424ebb5ab547"),
    ("imperia-applicants", "2026-09-18", 79): ("", "74f201170c746a9d31998e375c6eb8120218acc5054509b2e7add446cde6781c"),
    ("imperia-applicants", "2026-09-18", 131): ("SRL", "2716a6613a2e97045998075f4614f308b61f35fcb748abb35e649bb9607b54fb"),
    ("imperia-listed", "2026-09-18", 21): ("SRL", "bcad1d70c9d7faba2f5d58431013e62fbdaac34d4d07e800bacb6289e1602260"),
    ("imperia-listed", "2026-09-18", 51): ("SRL", "85ff5a620930b11e31a2d67f6092fc7ee10d9d1a109c840e4ad3668962592e9a"),
    ("imperia-listed", "2026-09-18", 141): ("SRL", "ad73608ceed2fa983a85f54be41c428ff342cc97c1fc83d68272b59d41e2c21e"),
    ("napoli-applicants", "2026-09-13", 416): ("SAS", "a6a95bbcce73222edb5cab2403350ff87e7556a7992115686bbf536824a98215"),
    ("napoli-applicants", "2026-09-13", 735): ("SRL", "4dc1e09ca03c68c3c823d998c122d28788334334e4fa0f11dd16127b5da722c9"),
    ("napoli-applicants", "2026-09-13", 779): ("SRL", "cbc4dd812dc8138a8d84419fcc3f887d8b3c492b9d1dcbd2d6e185486144f47e"),
    ("napoli-applicants", "2026-09-13", 1325): ("SRL", "ef01cf0e31b255018d9a47756fa148a5b08af9c8d4d3baff64b25c267c0bf69d"),
    ("napoli-listed", "2026-09-13", 402): ("SRL", "3d470a030a5c7a5ba3b939bcb3990dab25774326ae5332a37ffb817ea6bfb21e"),
    ("napoli-listed", "2026-09-13", 412): ("SRLS", "b7184cbd3dc821d7e51af419689583f6a41bda1580fe6a7601a0f2d5a6e154c0"),
    ("napoli-listed", "2026-09-13", 1911): ("SRL", "9b621beb6edd13188fb42af1841d0e1ea9b2b3f44d9c1183eb564467657a9f0e"),
    ("napoli-listed", "2026-09-13", 2221): ("SRL", "ffa7fe5dfc8179dc24c9ae59d34e904d009aa28f2ffe6532f79a185bbf970a16"),
    ("ravenna-combined", "2026-09-17", 13): ("SCARL", "f247f46402bed188d40f7ccf558a16ab35e2d2bfb127425bfdd7ab6fc398e875"),
    ("ravenna-combined", "2026-09-17", 58): ("", "ac3d4c15f1bcd44459c6133b7e1476b9c34a0af21e1f19d6279afa200cddc052"),
    ("ravenna-combined", "2026-09-17", 116): ("COOP", "80e06dd97f2910857167194f9c5aed2997e2803aa7f47161bb2d14b1e9ee921f"),
    ("ravenna-combined", "2026-09-17", 180): ("", "a9b6129ed7294a7ad150a4871ef6e75f654fceb367b3ece304c4ceb30180d390"),
    ("ravenna-combined", "2026-09-17", 204): ("", "b0be5df3c21924597688936ac9eec2c66d7b1d1a5cc35d1c8e99eec6a39e6081"),
    ("ravenna-combined", "2026-09-17", 268): ("SRL", "a34575714aadc31ecfada6fa5d31433e1b6cb82f4122ffc0d024cc49392985be"),
    ("ravenna-combined", "2026-09-17", 504): ("SRL", "d1ceddf76fe80ff9f3570863bb022228efee906f395eccb0e970131c4bd99835"),
    ("ravenna-combined", "2026-09-17", 575): ("SRL", "f98816889d321d3d89e3c4114738d09f7b799046d6a976ddc5de9924b2d54410"),
    ("avellino-applicants", "2026-09-01", 2): ("SRL", "4883225fdf46be6f2daea603349d09165385fa0ed4f402ec472ad4ff3e7f7f37"),
    ("avellino-applicants", "2026-09-01", 37): ("", "8c6b96fe676334571259f5e13f18d7cd2a7879a3bfd5342fc509cc8454897640"),
    ("avellino-applicants", "2026-09-01", 51): ("", "4344ff5495949984897bc6c85ad45ef53280d84f9bd2163452e018395684a80e"),
    ("avellino-applicants", "2026-09-01", 198): ("", "bc83ed1d8c992c507e07b4b1ee238e723a92f5d56bcb4ff871a5f1826edf011e"),
    ("avellino-listed", "2026-09-01", 150): ("", "b1e91bd4c175fecc9c4c7ad7f9791eed072710abf7b54fb81a3bca4fa11e0c33"),
    ("avellino-listed", "2026-09-01", 183): ("", "92a935b2724dcab4427e195a8d2c9c236505b4f64fc209851b5f51800c023cf0"),
    ("roma-applicants", "2026-09-14", 35): ("SRL", "f26d3bc94520ed803e7037fb87dde6d9ddb87636a7e1ae13a3433898726037b5"),
    ("roma-applicants", "2026-09-14", 162): ("COOP", "589a5045d518fe8dbf10c7e001fba7dfbf53430a74e07f50c521b2cf48bea80e"),
    ("roma-applicants", "2026-09-14", 167): ("SRL", "e2bceab5e4cd1b824afaa284bfa80f8b57b84fedc2f02177520fdcc37071ce95"),
    ("roma-applicants", "2026-09-14", 880): ("SRL", "eafadeb58b2a5f9db2cb4d70fd26a3eb11e2bc0190e40b23842bc9ca699932c2"),
    ("roma-applicants", "2026-09-14", 882): ("SRLS", "2272cdefa08eee7609113886ad5f956fe82dbd98ed73e52c6b02ab6c65d19e73"),
    ("roma-applicants", "2026-09-14", 1066): ("SRL", "b344be97eb72d35968cf16cbd6fb74d561ba68d75d17842a1ca50bc768ef73cc"),
    ("roma-applicants", "2026-09-14", 1440): ("", "24956a935996c28517a6b5583ec9e5462b7f9d7fb1896833232e7152b73b4cd5"),
    ("roma-applicants", "2026-09-14", 1495): ("SPA", "4a3eb019cb1bd2e64c4f67ab0221bf8c2c3c2f8490a1287595cc717857b84e39"),
    ("roma-applicants", "2026-09-14", 1600): ("SRL", "14029979e52b86073dfdca8080ce0616e6e94abfd3335452424a93fd06c13ccd"),
    ("roma-applicants", "2026-09-14", 2073): ("SCARL", "0546644631a4cf7fd65d9f64c8b96bfe5dc0982944be9e71ba47b780afc3e507"),
    ("roma-applicants", "2026-09-14", 2113): ("SRLS", "33ca44d6eb257c93976d725263136a9cb7dc8d17f4e0e8209221eec81a145b61"),
    ("roma-applicants", "2026-09-14", 2138): ("SRL", "710097d228526e0ed6df9b88ea665ce00f8119b3e0dbdd080b4cd37f9cca6247"),
    ("roma-listed", "2026-09-14", 1): ("SRL", "de0b8badee8ead1bfc8a8ef465b18c697494e2b11fc1337072947ea327856c5c"),
    ("roma-listed", "2026-09-14", 52): ("SRL", "a9f5a2a47944117fe839ee9b21500cb87c5408666654eeb6d893d4ed78e2a381"),
    ("roma-listed", "2026-09-14", 1260): ("SRL", "76efdb2d5f240b50b3e7ad2f3e279daaf843bbac1a956af781ab154ee61099a7"),
    ("roma-listed", "2026-09-14", 1675): ("SRL", "37837d5dd1f7cdb73f4a29943bb8f4ba5f6857ac5898c230db400a4707228346"),
    ("roma-listed", "2026-09-14", 1861): ("SRL", "2f6a271c235aacd6faa692c2134dd4b583bae262167b2c052702a23d6b6d4187"),
    ("macerata-listed", "2026-08-21", 104): ("SAS", "ee885e3a74503bfdf30f058e01946b893f509209d1bb0ff7f739cbacc2bad55e"),
    ("macerata-listed", "2026-08-21", 145): ("", "9aff23927fcf2ae7e19d9b1abbaa0ac3ec49ff92c7a723067cc004a33aab58fc"),
    ("macerata-listed", "2026-08-21", 146): ("SRL", "9c2a1f5e366f53ab3c85499d0b8dc8903982d34980f0fe4119b5c3a853f3eef7"),
    ("macerata-listed", "2026-08-21", 147): ("", "ead3fb15ab2cbf2ed1a2b73a81979af79d621187464f3d88f267f7b1eb3417d1"),
    ("macerata-listed", "2026-08-21", 340): ("", "a8a5b38c36c9e4e8dc200274db4906cd8008626ff65e954d71847b59b4edf431"),
    ("macerata-listed", "2026-08-21", 341): ("", "8966c92f52be069c5c46c4da356af6c7378c7ee76a7cd2c8785e5cedf139940f"),
    ("macerata-listed", "2026-08-21", 342): ("", "f4d5b3b9219b73e6d55473e84dfc3e49f231cf453662780b2ba5e39239fdc386"),
    ("macerata-listed", "2026-08-21", 343): ("SNC", "906f58f9d01f9b94f715e5c24ae99423b84a5f8c60d73388abc41284e2af1671"),
    ("macerata-listed", "2026-08-21", 410): ("", "ee53d4f9854a50fc030640ee1de75e7b2c4bfdaa19906684e15f8d7032034371"),
    ("macerata-listed", "2026-08-21", 433): ("", "240e27067bec0540eee6f150da9ae0420bd03c77526e355080f665d123321569"),
    ("macerata-listed", "2026-08-21", 484): ("SRLS", "b570d9f6d7522c62246b9412dd628d27c750e7f2350e389fb249dcf390b6b81d"),
    ("macerata-listed", "2026-08-21", 494): ("SRL", "57b54d5f597b1b544181b500f4e6f9c2ca8e3440d866c42bb5fba30960099e5b"),
    ("macerata-listed", "2026-08-21", 535): ("SRL", "3ac9cf06a180461dfe38675d5d08d894d26cda0e2a963d5f1cf26fbea2243882"),
    ("macerata-listed", "2026-08-21", 536): ("", "0923419c330944ed3568c8f79a80cd3db564069c6002889de68a41d4a8347b32"),
    ("macerata-listed", "2026-08-21", 537): ("SRL", "d1bf829de472a531153cc039d0b1c39291fba38b48da390e0a2828363db10bc7"),
    ("macerata-listed", "2026-08-21", 538): ("SNC", "de84149c64449192f539d0c1203ec1d83ffdb453a7aa69eee033b846ba9a72f7"),
    ("macerata-listed", "2026-08-21", 952): ("", "15218f1bc7ae98f5aad35e2c8c6406fbe66c645a122ad41c2ff91c8facd0dc2d"),
    ("macerata-listed", "2026-08-21", 1005): ("SRL", "009d54a121b0bba23433c5b7b40949e5d00cf79369b01ab1fb464e797be77fee"),
    ("macerata-listed", "2026-08-21", 1006): ("", "447bb37a98e76532965dddd5882be73d0b299855e69af92e2125b38ee6d8d829"),
    ("macerata-listed", "2026-08-21", 1007): ("SAS", "9dce3bd12660bb236408f45c6175565ad3b4c7ee933d3dca2231dc99f71aea06"),
    ("macerata-listed", "2026-08-21", 1008): ("", "a96b48620ecd5a58f1012a2dbe0f70e8c16c1c3a6a7dae50eb6a710d1e80e3d7"),
    ("macerata-listed", "2026-08-21", 1099): ("COOP", "4457434b20f6df37c721b466750b5387eeb8f8d48c5bc49e2afe82366f800bd6"),
    ("macerata-listed", "2026-08-21", 1182): ("", "ab73d58829bf183a2274334843b4f3be82b6714ce212d9feddf27b0d5e5a2f0b"),
    ("bari-applicants", "2026-08-31", 1): ("", "5c3d769271391508c73a466dc0e484b457ceb144e738781c663bcea78d2676d6"),
    ("bari-applicants", "2026-08-31", 32): ("SRL", "49ff28bf7d3983d485125458d594f9b3cac5ddc86332b378aff716790c19cf7c"),
    ("bari-applicants", "2026-08-31", 35): ("SRL", "e5f449891329c23d4c0b34b3fb52e688e9a3ddb78b0c1f4a2f80aecce3eecf22"),
    ("bari-applicants", "2026-08-31", 161): ("", "7bb6d66f914112886c06ddfd7c51d1f444bfdca891e7851bb4dc636f50f8a922"),
    ("bari-applicants", "2026-08-31", 277): ("SRL", "2cdbd152b1fb79b93156cf294b51718b1658408f094e89a1d3b5e3699e241dbd"),
    ("bari-applicants", "2026-08-31", 310): ("", "ac901d755001571adc5745d4be115ac7fe5901f90958326402750b23796561e7"),
    ("bari-applicants", "2026-08-31", 352): ("", "874cde57905fb6862fa84dd6ba0553a0eeeb019a443190177f4c50de3669aea9"),
    ("bari-applicants", "2026-08-31", 460): ("", "fcdcc23bf47cc72b9271cf67ca1b0538b721b72be45f3ec0412fa91f1dfa5926"),
    ("bari-applicants", "2026-08-31", 525): ("SRLS", "a7ec6193aa6d3e51f9d0f2bbda863ebe1e3a84bfef74b230fa70a950e13df751"),
    ("bari-applicants", "2026-08-31", 544): ("SRL", "ae860da82de3bfbe6e0c9993164d47063af621561f13057de8d649830bf1509f"),
    ("bari-applicants", "2026-08-31", 590): ("SRL", "0452c179f0f0af687935644a1bb23c5ddb9de7217d4188536764545830e01221"),
    ("bari-listed", "2026-08-31", 20): ("SRLS", "e1c56a135918176980a624673e61feedf05df51e565af22beaeb70fc880b4889"),
    ("bari-listed", "2026-08-31", 67): ("SNC", "36989f866069694b8e993e7c208039e0fbfb6b1145aa7628d0992500c26f0c5d"),
    ("bari-listed", "2026-08-31", 79): ("SRL", "16826f684234dbd8cbb501af7af0d3d61d00e25b0156232b26b3f620a454447d"),
    ("bari-listed", "2026-08-31", 357): ("SRL", "ada350a085bffb5d587455b983ef4c952c38b0c3883e3f2cf7f403d314186c7a"),
    ("bari-listed", "2026-08-31", 377): ("SRL", "09140614e1055cff2064ea3317caffce0591c88898cc59ce32efe201ec91eb26"),
    ("bari-listed", "2026-08-31", 400): ("SRL", "b03516ef032f6beed1e8506e84dd2e0f9611049ab226b79fb6013e9e978fc8d3"),
    ("bari-listed", "2026-08-31", 438): ("", "293efb6a4ea5043a522b3fabb6c5f29021f6a2b516183a15ed04560348710053"),
    ("bari-listed", "2026-08-31", 559): ("", "ff234f9b674de53a1f8fa66e25bdd2c1ee867aaa7feefe954bca71320a5fc97e"),
    ("bari-listed", "2026-08-31", 612): ("SRL", "a7895e5a6c8104d439be12a5df2128dedba46a4a1ed8c30552a4ff447c79a576"),
    ("bari-listed", "2026-08-31", 625): ("SNC", "42b7e039b59f225aca227acd85744b4b7e0b194a7ccf8976d32875d01510d40b"),
    ("bari-listed", "2026-08-31", 635): ("", "658376a6e76575dba9e589e83241830891516b39c305d26415e47332f496cc46"),
    ("bari-listed", "2026-08-31", 725): ("SRL", "7d79c404c3c13c7fbdba48f525455bc9c397a83700977ec0cb55c502aa4d9f2a"),
    ("bari-listed", "2026-08-31", 813): ("SRLS", "24c2ff9a69587412fbc945f1039c1b0bd77dc0c0f849e3e2203e585d208dd0c9"),
    ("bari-listed", "2026-08-31", 868): ("SNC", "5b5a38ec1d59cb0c0a29819776ec1c700d06efe1e1f2dabef2b224566d1aec75"),
    ("bari-listed", "2026-08-31", 931): ("SRL", "b0e1150cbcb087fdde867aaff0c5a1069fb7a7f167e8dd53d5d95da9e4316de9"),
    ("bari-listed", "2026-08-31", 939): ("SRLS", "0c1410d3e48332aced5f6c198cbf85c4a20e9a09c92a21be6b83d37506fbf713"),
    ("bari-listed", "2026-08-31", 1060): ("SRL", "6dfdbd1cc2ae85075206811372a926bf0d427493547c06f77f3c454a58055d9f"),
    ("pescara-listed", "2026-09-16", 10): ("SRL", "67692bd63c173fa43a9dcbf1d88d8cbb22c958682a59063d73a8470d2d5014fa"),
    ("pescara-listed", "2026-09-16", 43): ("COOP", "2279cd179d3e79bca59a61c7c7be2ec58b432d2cee3ec43941b6ec74bd1e7256"),
    ("pescara-listed", "2026-09-16", 53): ("SRL", "4e76320eae55d0cb1129435eaa5363108eb6ecfcd4c15bfe61677d516d7d0c31"),
    ("pescara-listed", "2026-09-16", 64): ("SNC", "8575366c278c6bdb12e1c6896f1225495157f097b08bfd746615ee37feacea15"),
    ("pescara-listed", "2026-09-16", 138): ("", "cc0cd8f9dc6ea3f4e3f00540d8b4a9dd72502e6f4917d5224a8dfd42f88c50f0"),
    ("pescara-listed", "2026-09-16", 164): ("", "c3c9038c3c4c9f981180900b62dc5cbdbaedccbfa21703d7708e13211d6a77d5"),
    ("pescara-listed", "2026-09-16", 172): ("SNC", "9f534fa4e9324336426f9a895ed3b04db0037febfe74862be326c9c21a3c57ea"),
    ("pescara-listed", "2026-09-16", 174): ("SRL", "08823cec4e5fcc1f4712cd6f7091a305ef210320e0981d3f2b03b6473ed88c47"),
    ("pescara-listed", "2026-09-16", 179): ("SRL", "e99eeed404a407a8ab30088ac167a10d4e5051d01ff6eca09893153f4fddb32d"),
    ("pescara-listed", "2026-09-16", 190): ("", "aa07d2c258206c021895480d635486e17e299f033a5e0fab5a2ca30a4f49b460"),
    ("pescara-listed", "2026-09-16", 204): ("SRL", "01ab6ea6ca2fb0199c88bfb5adcb860debfa0b62f0111081a0fcdbb310191a15"),
    ("pescara-listed", "2026-09-16", 229): ("SNC", "3d944d0aa9835a38b67983c2e53705b8f00f0a623bac676e2d8860c6b6bea15f"),
    ("pescara-listed", "2026-09-16", 247): ("SAS", "b07bda28c337882a960d17a5397e871180d2239c491d17c9f299c071c1faa996"),
    ("pescara-listed", "2026-09-16", 249): ("SAS", "0f98c67530d851c7b36b3f33da8f734dec0d82aea9bf525b813e09b0b48dad6f"),
    ("pescara-listed", "2026-09-16", 272): ("", "7824fd49581a2efb3fa24f805cbf3c043186e460f89e3a132b287dc4d61f351a"),
    ("pescara-listed", "2026-09-16", 327): ("SRL", "ae445602e4bb2ffee1f3f75ab1acd71237d4287155fc8f9e7a5b3f8e327519b1"),
    ("pescara-listed", "2026-09-16", 359): ("SRL", "5e04c1d3bc78bf88fc668271c2cee9fb625053746d4ac02ddbf4978d98a8c0a8"),
    ("pescara-listed", "2026-09-16", 381): ("SNC", "c267965bc6aa65e0c5c164339cc1b55022ec43e7b6b6f68cda833e6368b1df0a"),
    ("pescara-listed", "2026-09-16", 406): ("SRL", "f174bb0c6c0f2ca56ad471c2f686ce04dc83ae0312d957390788cc3a801f3d57"),
    ("pescara-listed", "2026-09-16", 424): ("", "3f2f9869ed8c1d9c32be4ddad6e9d94a81d6b21cd57527aea16fe505a6fb5e28"),
    ("pescara-listed", "2026-09-16", 433): ("SRL", "3d75930bad49d3ab4cf1fc73096c9ec9ea457ea8d94f54e28e9211417e7acb6a"),
    ("pescara-listed", "2026-09-16", 436): ("", "45afe234834d4e4e45ce4ab7ecc85083467bdc16b0b37eba202ce07dd6e5df2e"),
    ("pescara-listed", "2026-09-16", 447): ("SRL", "061c0d324c54e4c153841198480b55f77114c60b88342c6b4ad012579cad85ab"),
    ("pescara-listed", "2026-09-16", 481): ("SRL", "61454b45ce37df679a91fc5bc815e909bdc94004dfea1ca3906298c6dcfa5f4e"),
    ("pescara-listed", "2026-09-16", 485): ("SRLS", "2cf2533ca680efc9cae121c357df7a36e18fa0ece6135e5179fc1b9e6e81eb87"),
    ("pescara-listed", "2026-09-16", 492): ("SRL", "60bb073837818e71560efb752c949857aaf0f4cf1511dda301df1525c64bd9d6"),
    ("pescara-listed", "2026-09-16", 518): ("COOP", "6c78c4008371a05fd8630e73b14ca743833406cffd46402f8aaaf513a648933c"),
    ("pescara-listed", "2026-09-16", 526): ("SRL", "9dd546592cbc62e7354d338a0ea9a5034aba1b08da4c3a9a03ee5163e3885358"),
    ("pescara-listed", "2026-09-16", 538): ("", "01fd17d835f7bf917703a3e70bb20d05573ff473cc13108a949846cb79794db4"),
    ("pescara-listed", "2026-09-16", 557): ("SRL", "040ac550b1c2e9cdeef7fc6e37717c670df17feef80bb82e8346b3b22dfb082b"),
    ("pescara-listed", "2026-09-16", 568): ("", "ec0f9d80f0b6c67a2e885e5c79a290fd568da1fbe66a1c7452d7c276c2d6c1c3"),
    ("pescara-listed", "2026-09-16", 581): ("", "9e265ef6347b67bcd66dc168bc70ff158fdf7a6e883363e179f0232afe47e298"),
    ("pescara-listed", "2026-09-16", 595): ("", "9a982f83539c1cc0bd2fd3a1834c3886ba49ec1dd093a4f3a30d56ef3471ede5"),
    ("pescara-listed", "2026-09-16", 599): ("COOP", "8cec347d4e7dccffd52cc0ae4442dcf9c54eb2d95bc6c09d2ddef7ea2cf91d09"),
    ("agrigento-applicants", "2026-09-04", 79): ("SNC", "ae6d7358cc8db087c2fe27d64c8c0765c2c0d3c9543b04dc4647eba69a3a8fd3"),
    ("agrigento-applicants", "2026-09-04", 169): ("", "b002fdb2a60b7f033570c99b71378c8a412c591a0bf2327338519aef473ff107"),
    ("agrigento-listed", "2026-09-04", 211): ("SRL", "162edd74bf299aef6a47aea3e35541b156ac7719ed7b0bbfa3bc40b914c8eaad"),
    ("agrigento-listed", "2026-09-04", 602): ("", "aaf8e1ff6c7073af010112e1920ec2dd647cc349c407d07f2536db0f7ba3b6f8"),
    ("firenze-applicants", "2026-09-09", 96): ("", "0674c33e56a7bf01c61c74299e2dfcbe0f47dedeb942ed8e434ad8e01638ffaf"),
    ("firenze-listed", "2026-09-09", 128): ("", "d711ac7aad2efe8a3856c3911af11d95458fb3f1d69a9ab3362567e229c3e44d"),
    ("firenze-listed", "2026-09-09", 250): ("SNC", "bafeb6e55aab5bcadbeb379f35b7bda2312fc97b72625acb268482606d681010"),
    ("firenze-listed", "2026-09-09", 429): ("", "e7b3a2ab97b41336a3e838a16688335fc05877b08dd0aaf8e1afe04f94ce92ba"),
    ("foggia-applicants", "2026-09-10", 371): ("COOP", "f4acc4e9f8c308a3f847af3abf3df73dfa0c3495223774cd485c0059554d2f9b"),
    ("foggia-applicants", "2026-09-10", 524): ("", "53c21a164d351677f04c2df0c76e7ac39aee84de36a8cf2b03b82abfdf68ef89"),
    ("foggia-listed", "2026-09-08", 93): ("SRL", "5c79edd1aa1ff0ce4bdd203212f40cb9301b2ada009fde255d40b54889dd0fb1"),
    ("foggia-listed", "2026-09-08", 317): ("COOP", "8f5d54ffa29226d7cca61d902aa8e4e350865d710e39b32a43821e1cd5ea77ef"),
    ("milano-combined", "2026-09-21", 1864): ("SAS", "378c610c82d8342dee186c9d5e13b42b223b8cbaaa29a30123d3afe0f9d08813"),
    ("milano-combined", "2026-09-21", 1937): ("SRL", "96627815bf2772351ab48a04963180ef4a6a2ac50b314ffa4153f36d3a166849"),
    ("milano-combined", "2026-09-21", 2082): ("SRL", "b0953851c6645fa3bde37e31de01171bbc988c1679feb419f461ebbf223f91b4"),
    ("milano-combined", "2026-09-21", 2223): ("COOP", "b9333af7b976e61436dd8e793a44e078958967c7f3062a5b1409c2d3752aa1ed"),
    ("padova-listed", "2026-08-14", 425): ("SRL", "31d9cbb1836dc3354c5dd13a3b18772ab85ed9be5376b460b25826b7d7be1c06"),
    ("padova-listed", "2026-08-14", 485): ("SRL", "55816bfaba65aecb9657dbdde70a5982159bd1d15d80000615974702cda4a9d9"),
    ("padova-listed", "2026-08-14", 669): ("SRL", "720747a6e8ca5cfd0ffb476656436da8759ef01221f27a4e9954bc3aef9d8cc4"),
    ("padova-listed", "2026-08-14", 809): ("SPA", "5ffbce34d6023b6f590cd9a46dbe3165c442d57d5045666cc122134aeeb22e3f"),
    ("palermo-applicants", "2026-09-17", 108): ("", "f79b2e6f29912a60871086ac74e7fe2a7433fce659cf1f2196982746b2b4d9fc"),
    ("palermo-listed", "2026-09-18", 141): ("", "65b0d8f4ea4fbe3cd46606633c2a5d7203eb8271a9403798d485473a199df090"),
    ("palermo-listed", "2026-09-18", 260): ("", "50561bee2ef2c15c326c3c473f089b4e86e9aa2ddf9d4f7647a3cce3a859e148"),
    ("palermo-listed", "2026-09-18", 632): ("SRL", "776c53acc37a9d2a96640f4432352cb40555e17dd5d430ac29b9b4005bb23784"),
    ("chieti-listed", "2026-09-18", 41): ("SRL", "e0e1f9faeee8be3af24884f2b9082275a17fa31e9ae1b919f1ca688d64cd14f6"),
    ("chieti-listed", "2026-09-18", 57): ("SRL", "06533c57bdd09af2db77441ec196df4757e90b891f9481b99cc34ff7d8030fe3"),
    ("chieti-listed", "2026-09-18", 368): ("SRL", "740259948aff1b07e8c3d4a06a6f87c8c65c00cd141a5cde15e48d4c71150e37"),
    ("chieti-listed", "2026-09-18", 417): ("", "ac21a8407b3e8837834b095d7f0ebd842ef527acf95e5376aba26b48f1b2f568"),
    ("chieti-listed", "2026-09-18", 672): ("SRL", "4972929648e2d2284688f6136d283bba895212d7ad984a08ff55646625eeaf74"),
    ("modena-post-sisma-applicants", "2026-09-16", 6): ("", "bb1746842fc00e149fdb5a3d62a26e032aafa2db31c5a2dbe25d1790ec8f1de9"),
    ("modena-post-sisma-applicants", "2026-09-16", 8): ("", "e41673c93dedd3228101d432e48028cf67894c327d8e807f3628a17cda4f1099"),
    ("modena-provincial-applicants", "2026-09-16", 437): ("SAS", "2745e3b8cecfc83d7e45def21979e3f922334edf5fef5d78a50256bd583813aa"),
    ("modena-provincial-applicants", "2026-09-16", 471): ("SNC", "fda37b058b8cdc65830858ff353550ce683d0b04a45b3b9f712582a77e15be50"),
    ("modena-provincial-listed", "2026-09-16", 913): ("SRL", "1219f323ee8f626409d06922d91d92c95213d4531b5fb9ac002f7619621ebbac"),
    ("trapani-applicants", "2026-09-11", 2): ("SRLS", "3de8dd21d6dbcc983590a81c21653aa665a05d3a601eb56d9c6ba7454c083eeb"),
    ("trapani-applicants", "2026-09-11", 60): ("SRL", "9178b9de899e00a5073fc8cedf7d65ae3f954ee3a6533a04b88baf01bc772b1a"),
    ("trapani-applicants", "2026-09-11", 107): ("", "23baff74798d65822b731b4909edf43b2fef601efb2ea07a6c6e87c0c04f31e7"),
    ("trapani-applicants", "2026-09-11", 134): ("", "aa2af0c103fe5486d9004ec57e4d9c7d8c58f8d30162e8a108b82520d4b15baf"),
    ("trapani-listed", "2026-09-11", 52): ("SRLS", "b4c7892508a4c5ba7b20332fa6bd8a209d442f4d5fed7ef0fc9f4c0507defd0e"),
    ("perugia-applicants", "2026-11-05", 200): ("COOP", "b128c024a3b887fff6458ca6cd6a3ac7fe6fca6db3c51bceb72f7c256880921d"),
    ("perugia-applicants", "2026-11-05", 799): ("", "b665266ba729036630191d7f7f227c117474c0c809c0eb6bbc92e4134d9a84a2"),
    ("perugia-applicants", "2026-11-05", 1239): ("COOP", "82790f6d4c049944e129f26751abf81138e5e66bccc42496bb24885d184b5e82"),
    ("perugia-listed", "2026-11-05", 256): ("", "82bf27bc3f4de0d149bc6a4bb72430fc17fdf2c1ca8a34d604df52706c1f60f3"),
    ("perugia-listed", "2026-11-05", 647): ("", "50c6268d6b567f9bff6bdceaf960794c59b5fefb70bab2b907d135a0887916bb"),
    ("perugia-listed", "2026-11-05", 783): ("COOP", "967c486a6193311b08a9bc82b7c2a1dcb6043879adaeed8f1f387652455a5faf"),
    ("pordenone-provincial-applicants", "2026-09-01", 27): ("SRL", "fbbdb15e08d76a21fd6623b251499249d6fee34e52d25e4b759230d30976275d"),
    ("pordenone-provincial-listed", "2026-09-01", 93): ("SRL", "7de90e298ab28d94780f71a412778c55518b18b573c698029cc1a8f4bda74260"),
    ("pordenone-provincial-listed", "2026-09-01", 268): ("SNC", "fc59c7e5ff2953d5815f171303f1d81e76754ba000f18c6cb2d31af828d192da"),
    ("pordenone-provincial-listed", "2026-09-01", 353): ("", "f72420c91e7b53fd9d27772c85325471966dc6d9ab6b13236bac844cab31db22"),
    ("arezzo-listed", "2026-09-10", 282): ("COOP", "3f265062633e55703352af5d02a514a15d283f5f1fd3ad7f481c336e6d6a8eb7"),
    ("benevento-listed", "2026-08-31", 124): ("", "7f519119e66292a5bbcfc21e9d66611b5f07fa0446c47d0301cfc424cfe95b69"),
    ("bergamo-listed", "2026-08-27", 431): ("SRL", "34ee5a742a2bff78657f9871e062c49f5428b88b52e5376dd5ca18ebc6af1e84"),
    ("bolzano-bozen-listed", "2026-09-11", 811): ("SRL", "f99b146f166a3c1e80f99b80edfa98d6f6413a6f9e700aafc22b7a2ba6b6d526"),
    ("catanzaro-listed", "2026-09-10", 266): ("SRL", "4a24913ea712565a5018b9ff843b3c58ddda2a54c53dbf791dfabf654ff38647"),
    ("ferrara-reconstruction-listed", "2026-09-20", 685): ("SRLS", "81fa1a101d45dc1af7f77f1236c2a4cbcf0e4a69f2f3b349b45e6b93f041c736"),
    ("genova-listed", "2026-09-10", 639): ("SAS", "783ffda7fecf678433d8a1cdda12a130073f5d89d9cedf8f1a0473969b74d4cc"),
    ("gorizia-listed", "2026-09-13", 104): ("SAS", "6d60072c6f1e28c2fc27c9b6b65e2dc8179e53d8939f4a79ad9f653d5cd7316d"),
    ("lecce-applicants", "2026-09-09", 33): ("SRL", "683f954c045d6e25f2631ed2729331d2537830c2333b43594774f501ca665434"),
    ("messina-listed", "2026-09-11", 441): ("SRL", "b71cfae5b2619f78d84d7d77e45736777a2ae1bb84cab170aeff3578df1937aa"),
    ("piacenza-listed", "2026-09-21", 362): ("", "f1bea6091cac84d157d16ac23d8c75061d22249a75371fec6da488d213992c20"),
    ("siracusa-applicants", "2026-09-03", 92): ("SRL", "71af50a9ec57480f81d73f9067a24feb231b1a59cecd1a78a72a88db1f0c398f"),
    ("torino-listed", "2026-09-11", 1390): ("", "558d9393adcf268072f3c4e5730f05b8758d1d1caf3d40586a45bfb83b6126cf"),
    ("viterbo-listed", "2026-09-02", 205): ("SRL", "226bf2a14692018da4d7d48cededf59b27898ac9996535e4933e0a53405c76f3"),
    ("barletta-andria-trani-applicants", "2026-09-11", 27): ("SRL", "b2f83e443b71ad8dde009feaf799a13503bea3f1d66362cac82f4ee81b1736cd"),
    ("barletta-andria-trani-listed", "2026-09-11", 463): ("SRL", "4498114431d695bf083b56361389910c1b15ad72c829bf07994746b5fc94a504"),
    ("cosenza-combined", "2026-08-03", 450): ("SRL", "551d2fcc401b988e64ae79f0de73ff45cabbf3f1312a2e1f4871a75e1961f460"),
    ("cosenza-combined", "2026-08-03", 868): ("", "ba9d2962826de271e96bf8aa7a4db3ea2c2a336ad55fdd058d8f33624a774239"),
    ("frosinone-applicants", "2026-09-02", 4): ("SRL", "a143db4d46e4944f53214251aca7ce111a5087d462d8143d14d064a6193caaf1"),
    ("frosinone-listed", "2026-09-02", 414): ("SRL", "6d292f01ca4d8176c4cb4fac12bff4086a928ea4006dbf1232b6657dc18cb257"),
    ("pisa-listed", "2026-09-08", 181): ("SRL", "a84035784432643993685f6cedb1ff2daf36f71d7830e2ff1755b4c45be733f6"),
    ("pisa-listed", "2026-09-08", 363): ("", "dd79cb6ba2d30c758fa6632d474e4e15534baf24e727bd377adecbc8ed2228c7"),
    ("pistoia-applicants", "2026-08-21", 13): ("SRLS", "901a84c969f110344ece988e857b8236c17ff0a861128959f7edc4081ce425be"),
    ("pistoia-applicants", "2026-08-21", 33): ("APS", "36d119bea4f59479ebfe4c8c4972215b2598afbf0c0dbf9b7ece4a18625afdee"),
    ("trento-listed", "2026-09-11", 978): ("SAS", "afa30c696b58748e7c5434f13cf97dd0ba3c1a255b75ef8d83d266158f581416"),
    ("trento-listed", "2026-09-11", 1140): ("COOP", "7fa6c879a109256885d831dac0c01b81de7550b427da071ece974ca8b77070bc"),
    ("belluno-combined", "2026-09-02", 63): ("SRL", "7d6bbda65f6a1aa16356b54a30e338ad932f2b3bdd2c9df0c66d36392bcaf062"),
    ("belluno-combined", "2026-09-02", 76): ("SNC", "b25a6e5f7c7fb8773b61f0e6f890884551760c25419edca9a84d54e46c4b41ea"),
    ("belluno-combined", "2026-09-02", 307): ("SAS", "63307526dda4cae02abe136d178bd1d42aea6b440f3ef8e50342fdb90300feaf"),
    ("bologna-post-sisma-listed", "2026-08-14", 145): ("COOP", "81cc9e2ee711ea8bc148f676b94a107300ab6f3caea9f0c75a6182c1678168f2"),
    ("bologna-provincial-listed", "2026-08-14", 353): ("COOP", "87e10e619aa2283241c97c79e183f59a9ae8e0b3aaa3a3ebde74b8e307f2b4a0"),
    ("bologna-provincial-listed", "2026-08-14", 729): ("COOP", "ab25fcaef5b11ebaf5883e834705a3b923fba508455e3f810dbd4722b0d69370"),
    ("caltanissetta-applicants", "2026-09-09", 131): ("SRL", "12e57ebc52958dd1da3eeabe65327f52c1ad1401558196c43bceaeb40b5a1a18"),
    ("caltanissetta-listed", "2026-09-09", 179): ("SRL", "3b254e62b3e9a30ec76545aef3d59eac901821412f0a9bedf3629a9fbad46916"),
    ("caltanissetta-listed", "2026-09-09", 391): ("SRL", "13266c0f9eb60de5c596aae1b9ab53c9d2bbf6883ee3bbfd593406fe90c5cf54"),
    ("caserta-applicants", "2026-08-31", 189): ("", "82729ac64562478ded5ddff225d643c1618f30906bad808f52b5b8cd376bbd3b"),
    ("caserta-listed", "2026-08-31", 166): ("", "b46c22f50d7f87631badece60b5e84ccfba9fc092cb3923d4b20a59cf01d7bb5"),
    ("caserta-listed", "2026-08-31", 464): ("SRLS", "6aa10b83c4e891a36b201d645103bab0056d0ce30183a736ba63f6f742c4e9d6"),
    ("parma-operational", "2026-09-05", 7): ("SAS", "a45c250b329c8a01ca677233f5e4cac91de1d8713992b8d9a84735984e95482e"),
    ("parma-operational", "2026-09-05", 51): ("SRL", "df2c884febb9288a46ea7285cd3c062f59e946a4eb994de37655827bfd33f5a6"),
    ("parma-operational", "2026-09-05", 964): ("SRL", "6d0a4e8090324b99bb72844aea54b9243bb978c9c91c7ab19e95a4816042b688"),
}


def matched_form(key, day, name):
    from hashlib import sha256
    if not isinstance(name, str):
        return None
    return SPELLINGS.get((key, day, sha256(name.encode()).hexdigest()))


SPELLINGS = {
    ("brindisi-listed", "2026-12-18", "366456058349fc551e27bf4e879a437dd7cdf23542bb90094d368165691a3961"): "SRL",
    ("cagliari-listed", "2026-12-13", "813915a477c49c3c446976c0cadd1effb4fd8744879cbc9038ddae633e0d1863"): "",
    ("cagliari-listed", "2026-12-13", "eb47bd8e42ae6319d4009ae8988027e795296839fa9112b136b8d5fd341b9f94"): "SRLS",
    ("lucca-listed", "2026-12-15", "1d1a4248c714caad30075178359a22d7eef86be8666230357669f6b3e651f5ac"): "SNC",
    ("lucca-listed", "2026-12-15", "34ddc586d4c9097cfb36280b0ecd3809df504fffa63b3c0314e69b7eb2b3d725"): "COOP",
    ("lucca-applicants", "2026-12-15", "6dc60c897f0b8f862ed7398db28589554a6a5560604d992228863ed5333e32b1"): "SNC",
    ("brescia-listed", "2026-12-15", "f0c7f75b0e364c3ec5f17d6176525cdc2d7f9048034954344f6d8432344d85a0"): "SRL",
    ("brescia-listed", "2026-12-15", "7336d505fa2db3b18eb3f554c29411ae06c9aa9426287c7e36614335e1f735a0"): "",
    ("brescia-listed", "2026-12-15", "d7f0ddda942ee21ff1e1fb4159f09f07e5c6b9a509d92af3f7c0ca37a5d0d08a"): "SRL",
    ("brescia-listed", "2026-12-15", "99c38a382a3b893eb250413213450a7c539801fa58192990345ac7592a0d8eb3"): "SRL",
    ("brescia-listed", "2026-12-15", "815242f25e0c357787f30e4ae3f329b06f45fb504c56dc3c44ef54ba40197614"): "SRL",
    ("brescia-applicants", "2026-12-15", "406e0cbab68450a23e7e09d2116913de4bf601de29ada6910df13659771880bb"): "SRL",
    ("brescia-applicants", "2026-12-15", "7f4790fe8c912fe68448cd048b591cebb0d7503e264dff9c8d555cd35aa52dee"): "SRL",
    ("brescia-applicants", "2026-12-15", "dc6e2a6d1189ea321c195700c1e6ff11f13ced86bf90b903f42f84c0247f229c"): "SRL",
    ("brescia-applicants", "2026-12-15", "bb6e5951364cd8dd50ceec486bf03ab19406e7a1ff091434c0a1450beee13bee"): "SRL",
}



def confirmed_cagliari(key, day, row, parser):
    """Pin the complete observation, including its ordinal and empty name."""
    return ((key, day) == ("cagliari-listed", "2026-12-13")
            and row["name"] == "" and row["identifier"] == "" and row["source_codes"] == []
            and parser.digest(parser.encode(row)) == "12a95d084618f3944578972562c673c3cbdcaf58a20734203317e81aac8e21e8")

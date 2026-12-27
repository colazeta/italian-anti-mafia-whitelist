"""Approved presentation of individual residual observations in the pinned registry."""
import re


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
    return name


# Complete projected row hashes, including edition, status, dates and empty code fields.
APPROVED = {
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



def confirmed_cagliari(key, day, row):
    """Pin the complete observation, including its ordinal and empty name."""
    from .companies import digest, encode
    return ((key, day) == ("cagliari-listed", "2026-12-13")
            and row["name"] == "" and row["identifier"] == "" and row["source_codes"] == []
            and digest(encode(row)) == "12a95d084618f3944578972562c673c3cbdcaf58a20734203317e81aac8e21e8")

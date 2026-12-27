"""Approved presentation of individual residual observations in the pinned registry."""
import re


def recover_name(records, ordinal, parser):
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

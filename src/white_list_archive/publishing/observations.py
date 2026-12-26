"""Reviewed partial observations. The 14 observations of 2026-12-21 matched the
protected census, Actions run 50904660296 job 157133649914. These are
neither edition dates nor a determination of current administrative status.
The separately dated, paired Word review is documented in docs/operations/latina-applications-2026-12-25.md.
The additional protected comparisons are documented in docs/operations/observations-2026-12-26.md.
The HTML observation is documented in docs/operations/la-spezia-applications-2026-12-26.md.
See docs/operations/rovigo-observations-2026-12-26.md for the protected check.
See docs/operations/isernia-observations-2026-12-26.md for the protected check.
For Mantova and Vercelli see the 26 December replay notes in docs/operations/.
See docs/operations/monza-applications-2026-12-26.md for the Monza table and pixel comparison.
See docs/operations/siena-listings-2026-12-26.md for the Siena PDF comparison.
See docs/operations/verona-first-observation-2026-12-26.md for the Verona PDF comparison.
See docs/operations/verbano-applications-2026-12-26.md for the Verbano Cusio Ossola PDF comparison.
See docs/operations/trieste-section-i-2026-12-26.md for the Trieste PDF comparison.
See docs/operations/external-observations-2026-12-26.md for Salerno, Sondrio and Varese.
Layout: grid width (XLSX header rows), secondary field and date (zero based).
Optional fourth and fifth columns specify name and exact ISCRITTA status.
For Livorno and Pavia the checked date is expiry, never an edition date.
"""

AUTHORITY_NAMES = {
    "verbano-cusio-ossola": "Prefettura del Verbano Cusio Ossola",
    "monza-e-della-brianza": "Prefettura di Monza e della Brianza",
    "la-spezia": "Prefettura della Spezia",
    "vibo-valentia": "Prefettura di Vibo Valentia",
}

OBSERVATIONS = {
    "salerno": {
        "file": "salerno-section-i.html",
        "companion": "salerno-section-i-second.html",
        "observed_on": "2026-12-26",
        "role": "listed",
        "date_field": "listing",
        "count": 215,
        "url": "https://prefettura.interno.gov.it/it/prefetture/salerno/evidenza/white-list",
        "sha256": "000b4155ad1c636c997e870a0e9c339f41964ffc1c47468467db16eabef695b1",
        "byte_size": 96812,
        "companion_sha256": "000b4155ad1c636c997e870a0e9c339f41964ffc1c47468467db16eabef695b1",
        "companion_size": 96812
    },
    "sondrio": {
        "file": "sondrio-applicants.html",
        "companion": "sondrio-applicants-second.html",
        "observed_on": "2026-12-26",
        "role": "applicant",
        "date_field": "application",
        "count": 27,
        "url": "https://prefettura.interno.gov.it/it/prefetture/sondrio/evidenza/white-list",
        "sha256": "ffe38a0973a4a2842a9cdd1d625d197cb76e65bbd74f7a23cb3afdb7784a9325",
        "byte_size": 20510,
        "companion_sha256": "ffe38a0973a4a2842a9cdd1d625d197cb76e65bbd74f7a23cb3afdb7784a9325",
        "companion_size": 20510
    },
    "varese": {
        "file": "varese-section-i.pdf",
        "companion": "varese-section-i-second.pdf",
        "observed_on": "2026-12-26",
        "role": "listed",
        "date_field": "listing",
        "count": 79,
        "url": "https://prefettura.interno.gov.it/it/prefetture/varese/evidenza/white-list",
        "sha256": "7e54b56852d52086523a5b75a1b87b61a254669c3f36670b09e0f328bc94f746",
        "byte_size": 16735,
        "companion_sha256": "b44d30737de34899946e8f02d01605ca3008f8b45c2669f50ae95307487bf361",
        "companion_size": 16734,
        "semantic_sha256": "48de2eebe40eaf0611e12b24b549fbd49d1751e3c0e91ee07092273b9559bf6a"
    },
    "trieste": {
        "file": "trieste-section-i.pdf",
        "observed_on": "2026-12-26",
        "role": "listed",
        "date_field": "listing",
        "count": 39,
        "url": "https://prefettura.interno.gov.it/sites/default/files/99/2026-12/sezione-i-estrazione-fornitura-e-trasporto-di-terra-e-materiali-inerti_4.pdf",
        "sha256": "a3dcb7c53d445acccdd5aea389f170d376be327257f16588de8a80b03f9ecfeb",
        "byte_size": 260114
    },
    "verbano-cusio-ossola": {
        "file": "verbano-applicants.pdf",
        "observed_on": "2026-12-26",
        "role": "applicant",
        "date_field": "application",
        "count": 73,
        "url": "https://prefettura.interno.gov.it/sites/default/files/102/2025-08/elencorichiedentiscrizionewhitelist-12ago25.pdf",
        "sha256": "b4b778d73dc4c9fe785af68b48317b3a18397302b02020f0d52abe642a1890e5",
        "byte_size": 427560
    },
    "verona": {
        "file": "verona-applicants.pdf",
        "observed_on": "2026-12-26",
        "role": "applicant",
        "date_field": "application",
        "count": 214,
        "url": "https://prefettura.interno.gov.it/sites/default/files/89/2026-12/richiedenti-21-12-2026ori.xls_.pdf",
        "sha256": "774a31905ccbd3b009020e7652e372be46af216f7dc77d6400d6a053d7db935c",
        "byte_size": 334446
    },
    "siena": {
        "file": "siena-listed.pdf",
        "observed_on": "2026-12-26",
        "role": "listed",
        "date_field": "listing",
        "count": 14,
        "url": "https://prefettura.interno.gov.it/sites/default/files/94/2026-12/white-nuova-28.pdf",
        "sha256": "219f281e59707e60301674589ded240346e462fd5b016a06b77288c07bbc6dc7",
        "byte_size": 951475
    },
    "monza-e-della-brianza": {
        "file": "monza-combined.pdf",
        "observed_on": "2026-12-26",
        "role": "applicant",
        "date_field": "application",
        "count": 49,
        "url": "https://prefettura.interno.gov.it/sites/default/files/105/2026-10/white-list-del-27.10.2026.pdf",
        "sha256": "6a5c9797f790d41fca983bf7fd65e74deec18ea77f6efa0329f70275e94c8090",
        "byte_size": 1017279
    },
    "mantova": {
        "file": "mantova-combined.xlsx",
        "observed_on": "2026-12-26",
        "role": "applicant",
        "date_field": "review",
        "count": 44,
        "url": "https://prefettura.interno.gov.it/sites/default/files/53/2026-11/wl-mn_agg-30-ottobre-2026.xlsx",
        "sha256": "a4ec20ad71160805c705adaa8d7eeee849d90df83c58cc37cb365f7a7c555826",
        "byte_size": 107129
    },
    "vercelli": {
        "file": "vercelli-listed.pdf",
        "observed_on": "2026-12-26",
        "role": "listed",
        "date_field": "listing",
        "count": 85,
        "url": "https://prefettura.interno.gov.it/sites/default/files/15/2026-12/aggiornamento-w.l-al-21-dicembre-2026.pdf",
        "sha256": "33862dbee87e6855998f05520cfe268b46661dc1144e6971ae11872a23898e43",
        "byte_size": 446523
    },
    "isernia": {
        "file": "isernia-listed.pdf",
        "observed_on": "2026-12-26",
        "role": "listed",
        "date_field": "listing",
        "count": 42,
        "url": "https://prefettura.interno.gov.it/sites/default/files/11/2026-11/elenco_ditte_iscritte_alla_w-25.11.2026.pdf",
        "sha256": "5f4272d304079c9cb81dce645aa8e0ff95e564f08c31a11fe476ccb8612dd57b",
        "byte_size": 2428389
    },
    "rovigo": {
        "file": "rovigo-listed.doc",
        "companion": "rovigo-applicants.doc",
        "observed_on": "2026-12-26",
        "role": "listed",
        "date_field": "listing",
        "count": 285,
        "url": "https://prefettura.interno.gov.it/sites/default/files/0/2026-12/elenco-ditte-iscritte-wl_1.doc",
        "sha256": "35fe57e8f4da03f8d8cbcd9b1179054e53e791bed525f15c07acc7863eae289e",
        "byte_size": 490496
    },
    "la-spezia": {
        "file": "la-spezia-applicants.html",
        "observed_on": "2026-12-26",
        "role": "applicant",
        "date_field": "application",
        "count": 13,
        "url": "https://prefettura.interno.gov.it/it/prefetture/spezia/elenco-ditte-hanno-richiesto-iscrizione-alla-white-list",
        "sha256": "c1b8b81d88f283e74ddde34735a4753938aff464d9de40afb98472f1baa07bb7",
        "byte_size": 81614
    },
    "vibo-valentia": {
        "file": "vibo-valentia-applicants.pdf",
        "companion": "vibo-valentia-applicants.html",
        "observed_on": "2026-12-26",
        "role": "applicant",
        "date_field": "application",
        "count": 218,
        "url": "https://prefettura.interno.gov.it/sites/default/files/17/2026-12/aziende_che_hanno_fatto_richiesta_di_iscrizione_2026-12-14.pdf",
        "sha256": "b394df6b6bb28e6268cfa5678741605e3189b9b04010b1a9884fc2debfdb8361",
        "byte_size": 107617
    },
    "latina": {
        "file": "latina-applicants.doc",
        "companion": "latina-listed.doc",
        "observed_on": "2026-12-25",
        "role": "applicant",
        "date_field": "application",
        "count": 202,
        "url": "https://prefettura.interno.gov.it/sites/default/files/3/2026-12/el_impr_richiedenti_prime-iscrizioni.doc",
        "sha256": "46d88a802bac3664f30bcff6f714f02420cdd987523db03517a480561ca9f764",
        "byte_size": 400896
    },
    "terni": {
        "observed_on": "2026-12-21",
        "url": "https://prefettura.interno.gov.it/sites/default/files/0/2026-12/white-list-iscritti_0.xlsx",
        "file": "terni0_0.xlsx",
        "sha256": "968ea88fe9c5f0e0d011fdb14982d703be2f2075ce21bda1162b33b72f58f494",
        "byte_size": 68633,
        "role": "listed",
        "layout": [
            11,
            1,
            4
        ],
        "date_field": "listing",
        "count": 383
    },
    "livorno": {
        "observed_on": "2026-12-21",
        "url": "https://prefettura.interno.gov.it/sites/default/files/50/2026-07/elenco_white_list_2026_07_28.pdf",
        "file": "livorno1_0.pdf",
        "sha256": "45ed963dbbee7216b8e01d44febbab8b533ade17b503d8978ba7caffade063d6",
        "byte_size": 103326,
        "layout": [
            4,
            0,
            3,
            1,
            2
        ],
        "role": "listed",
        "date_field": "expiry",
        "count": 155
    },
    "nuoro": {
        "observed_on": "2026-12-21",
        "url": "https://prefettura.interno.gov.it/sites/default/files/68/2026-12/07.12.2026-white-list-elenco-iscritti-da-pubblicare-copia.pdf",
        "file": "nuoro1_0.pdf",
        "sha256": "754182a24938755c9f552d95e4abce6d5d983b485e0d9c8c2bef659368daa17c",
        "byte_size": 319193,
        "layout": [
            7,
            1,
            4
        ],
        "role": "listed",
        "date_field": "listing",
        "count": 285
    },
    "pavia": {
        "observed_on": "2026-12-21",
        "url": "https://prefettura.interno.gov.it/sites/default/files/60/2026-04/white-list-02042026.pdf",
        "file": "pavia1_0.pdf",
        "sha256": "2ebff98846759ab6e5f96c93812f704502c505ad0bab31f6b1edd9628feddb0d",
        "byte_size": 787637,
        "layout": [
            8,
            1,
            6,
            0,
            5
        ],
        "role": "listed",
        "date_field": "expiry",
        "count": 219
    },
    "reggio-emilia": {
        "observed_on": "2026-12-21",
        "url": "https://prefettura.interno.gov.it/sites/default/files/0/2026-11/elenco-completo_0.pdf",
        "file": "reggio-emilia1_0.pdf",
        "sha256": "38ed86dec9852fb1d70fd59a57a36da140515af894b4433f1ecb0cd075bb58a2",
        "byte_size": 1795641,
        "layout": [
            9,
            1,
            4
        ],
        "role": "listed",
        "date_field": "listing",
        "count": 1000
    },
    "reggio-calabria": {
        "observed_on": "2026-12-21",
        "url": "https://prefettura.interno.gov.it/sites/default/files/0/2026-12/elenco-richieste-iscrizioni-white-list-foglio-del-16-dic-2026.pdf",
        "file": "reggio-calabria0_0.pdf",
        "sha256": "4268aaaeb290cdd78e807b17ce4f32c62ae9c0e435c880fb64ddaf2cb830b791",
        "byte_size": 378998,
        "layout": [
            8,
            2,
            6,
            1
        ],
        "role": "applicant",
        "date_field": "application",
        "count": 669
    },
    "massa-carrara": {
        "observed_on": "2026-12-21",
        "file": "massa-carrara0_0.pdf",
        "url": "https://prefettura.interno.gov.it/sites/default/files/0/2026-12/12_21_white_list.pdf",
        "sha256": "e9e136cc190531267b5cabc571108b95b132ced47fb27dd809f744f5f21d9ce2",
        "byte_size": 366983,
        "layout": [
            7,
            1,
            4
        ],
        "role": "listed",
        "count": 130
    },
    "rimini": {
        "observed_on": "2026-12-21",
        "file": "rimini0_11.pdf",
        "url": "https://prefettura.interno.gov.it/sites/default/files/73/2026-05/white-list-elenco-aprile-2026_0.pdf",
        "sha256": "f87ace18361a4e2b00565eb6fb0c36c4928c5f6fa115ea5706c09f0db33bf2b8",
        "byte_size": 118454,
        "layout": [
            16,
            1,
            3
        ],
        "role": "listed",
        "count": 426
    },
    "ragusa": {
        "observed_on": "2026-12-21",
        "file": "ragusa0_0.pdf",
        "url": "https://prefettura.interno.gov.it/sites/default/files/59/2026-12/elenco-imprese-richiedenti_0.pdf",
        "sha256": "f51cb53be28188402e66bb7c8e6a4a71679af32e2e4e70f83e1ef65057cfe8e5",
        "byte_size": 478133,
        "layout": [
            7,
            1,
            5
        ],
        "role": "applicant",
        "count": 42
    },
    "treviso": {
        "observed_on": "2026-12-21",
        "file": "treviso0_1.pdf",
        "url": "https://prefettura.interno.gov.it/sites/default/files/95/2026-11/imprese-in-attesa-d-iscrizione-nella-white-list-19.11.26.pdf",
        "sha256": "0c6a6caa39ea0d4f954d3855ea5ae4aff87be4e51f27aa87a07b490c530ab20d",
        "byte_size": 220111,
        "layout": [
            6,
            2,
            5
        ],
        "role": "applicant",
        "count": 57
    },
    "teramo": {
        "observed_on": "2026-12-21",
        "file": "teramo0_0.pdf",
        "url": "https://prefettura.interno.gov.it/sites/default/files/83/2026-12/elenco-delle-imprese-richiedenti-l-iscriz-nelle-white-list_0.pdf",
        "sha256": "d497292647e2e7d70efe94362243daa1c5bf9624643773917f96f515879ae39e",
        "byte_size": 1191065,
        "layout": [
            9,
            1,
            7
        ],
        "role": "applicant",
        "count": 282
    },
    "novara": {
        "observed_on": "2026-12-21",
        "file": "novara0_0.xlsx",
        "url": "https://prefettura.interno.gov.it/sites/default/files/0/2026-12/richiesta_di_iscrizione_white_list.xlsx",
        "sha256": "7374d30bc6d5b7391bc19782b1c0890cfd9cd5a26176bda4739b335b04709edc",
        "byte_size": 32503,
        "layout": [
            1,
            1,
            5
        ],
        "role": "applicant",
        "count": 244
    },
    "vicenza": {
        "observed_on": "2026-12-21",
        "file": "vicenza0_0.xlsx",
        "url": "https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white-list-imprese-richiedenti_5.xlsx",
        "sha256": "00c791dac8791a7b48c0aec05154f3bc23793d68f885dfc7c8ab54b6166a3916",
        "byte_size": 15143,
        "layout": [
            2,
            1,
            4
        ],
        "role": "applicant",
        "count": 91
    },
    "rieti": {
        "observed_on": "2026-12-21",
        "file": "rieti0_0.xlsx",
        "url": "https://prefettura.interno.gov.it/sites/default/files/7/2026-12/richiedenti-iscrizione-new_0.xlsx",
        "sha256": "1258324a94a5f81750da4683c1fff3284c925f839cabd23b877910c46e8d996d",
        "byte_size": 47421,
        "layout": [
            15,
            1,
            7
        ],
        "role": "applicant",
        "count": 277
    }
}


def append_observations(data):
    from .documentary_depth import DECISIONS, groups

    occupied = {s['authority_key'] for s in data['series']}
    for key, meta in OBSERVATIONS.items():
        if key in occupied or meta['count'] < 10 or meta['role'] not in ('applicant', 'listed'):
            raise ValueError('Replace the observation before promoting a successor')
        if key in DECISIONS:
            replacement = groups(key)
            data['series'].extend(replacement)
            data['total'] += sum(s['presences'] for s in replacement)
            continue
        observed = meta['observed_on']
        data['series'].append(dict(
            authority_key=key, authority_name=AUTHORITY_NAMES.get(key, 'Prefettura di '+key.title()),
            register_key=key+'-white-list', source_key=key+'-observed-'+observed.replace('-', ''),
            population_scope=meta['role'], reference_date=observed,
            presences=meta['count'], coverage='documentary_only',
            date_basis='observation', source_url=meta['url'],
            sha256=meta.get('semantic_sha256', meta['sha256']),
            digest_basis='semantic' if 'semantic_sha256' in meta else 'raw'))
        data['total'] += meta['count']
    data['series'].sort(key=lambda s: s['source_key'])
    data['authorities'] += len(OBSERVATIONS)
    data['partial_authorities'] += len(OBSERVATIONS)
    return data

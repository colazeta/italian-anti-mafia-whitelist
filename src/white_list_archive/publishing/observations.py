"""Reviewed partial observations, 2026-12-21. Original hashes matched the
protected census, Actions run 50904660296 job 157133649914. These are
neither edition dates nor a determination of current administrative status.
Layout: grid width (XLSX header rows), secondary field and date (zero based).
"""

OBSERVATIONS = {
    "massa-carrara": {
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
    occupied = {s['authority_key'] for s in data['series']}
    for key, meta in OBSERVATIONS.items():
        if key in occupied or meta['count'] < 10 or meta['role'] not in ('applicant', 'listed'):
            raise ValueError('Replace the observation before promoting a successor')
        data['series'].append(dict(
            authority_key=key, authority_name='Prefettura di '+key.title(),
            register_key=key+'-white-list', source_key=key+'-observed-20261221',
            population_scope=meta['role'], reference_date='2026-12-21',
            presences=meta['count'], coverage='documentary_only',
            date_basis='observation', source_url=meta['url'], sha256=meta['sha256']))
        data['total'] += meta['count']
    data['series'].sort(key=lambda s: s['source_key'])
    data['authorities'] += len(OBSERVATIONS)
    data['partial_authorities'] += len(OBSERVATIONS)
    return data

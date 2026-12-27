const assert=require('node:assert/strict');
const {robotDateInText,robotDocumentDate,robotDocumentHistory,robotLatestDocument,robotLatestFile}=require('../public-site/robots.js');
assert.equal(robotDocumentDate('https://example.org/white_list_06_11_2026.pdf'),'2026-11-06');
assert.equal(robotDocumentDate('https://example.org/white_list_2026-11-13.xlsx'),'2026-11-13');
assert.equal(robotDocumentDate('https://example.org/elenco-iscritte-4-settembre-2026.pdf'),'2026-09-04');
assert.equal(robotDocumentDate('https://example.org/white-list-iscritti-aggiornato-13-novembre-2026.xlsx'),'2026-11-13');
assert.equal(robotDocumentDate('https://example.org/elenco_29_FEBBRAIO_2024.pdf'),'2024-02-29');
assert.equal(robotDocumentDate('https://example.org/elenco_31-aprile-2026.pdf'),'');
assert.equal(robotDocumentDate('https://example.org/white_list_2026-02-30.pdf'),'');
assert.equal(robotDocumentDate('https://example.org/2026-11/elenco-imprese-iscritte.pdf'),'');
assert.equal(robotDocumentDate('https://example.org/white-list-06-11-2026-13-novembre-2026.pdf'),'');
assert.equal(robotDateInText('Elenco aggiornato al 4 settembre 2026'),'2026-09-04');
assert.equal(robotDateInText('Elenco senza data'),'');
assert.equal(robotDocumentDate(null),'');
const dated='https://prefettura.interno.gov.it/sites/default/files/white_list_06_11_2026.pdf';
const undated='https://prefettura.interno.gov.it/sites/default/files/elenco-imprese-iscritte.pdf';
const other='https://prefettura.interno.gov.it/sites/default/files/elenco-imprese-richiedenti.pdf';
const irrelevant='https://prefettura.interno.gov.it/sites/default/files/elenco-mezzi-sequestrati.pdf';
const report={
  document_observations:{
    [dated]:{first_seen_at:'2026-11-13T12:00:00Z'},
    [undated]:{first_seen_at:'2026-11-14T13:00:00Z'},
    [other]:{first_seen_at:'2026-11-14T11:00:00Z'},
    [irrelevant]:{first_seen_at:'2026-11-14T15:00:00Z'}
  },
  discovered_documents:[dated,undated,other,irrelevant],
  resources:{
    [dated]:{role:'candidate',capture_history:[{sha256:'a'},{sha256:'a'},{sha256:'b'}]},
    [undated]:{role:'candidate',capture_history:[{sha256:'c'}]},
    [other]:{role:'candidate'}
  }
};
assert.equal(robotDocumentHistory(report).length,3);
assert.equal(robotDocumentHistory(report).find(d=>d.url===dated).versions,2);
assert.equal(robotLatestDocument(report),'2026-11-06');
assert.equal(robotLatestFile(report).url,dated);
const noDated={...report,resources:{[undated]:report.resources[undated],[other]:report.resources[other]},
  document_observations:{[undated]:report.document_observations[undated],[other]:report.document_observations[other]},
  discovered_documents:[undated,other]};
assert.equal(robotLatestDocument(noDated),'');
assert.equal(robotLatestFile(noDated).url,undated);
assert.equal(robotLatestFile(noDated).date,'');
assert.equal(robotLatestFile(noDated).name,'elenco-imprese-iscritte.pdf');
assert.deepEqual(robotDocumentHistory(null),[]);
assert.equal(robotLatestFile(null),null);


// Publication gap counts only document candidates demonstrably later than
// the exact selected public source edition; it never interprets the count as approvals.
const {robotPublicationGap,robotLastPublishedDate}=require('../public-site/robots.js');
const source=(source_key,population_scope,reference_date,sha256='published-'+source_key,register_key='ordinary')=>
  ({source_key,population_scope,reference_date,sha256,register_key});
const published=[
  source('catania-listed','listed','2026-11-06'),
  source('catania-applicants','applicant','2026-11-06')
];
const listedUrl='https://prefettura.interno.gov.it/sites/default/files/18/2026-11/white-list-iscritti-aggiornato-13-novembre-2026.xlsx';
const applicantsUrl='https://prefettura.interno.gov.it/sites/default/files/18/2026-11/white-list-richiedenti-aggiornato-13-novembre-2026.xlsx';
const publishedUrl='https://prefettura.interno.gov.it/sites/default/files/18/2026-11/white-list-iscritti-aggiornato-06-novembre-2026.xlsx';
const undatedUrl='https://prefettura.interno.gov.it/sites/default/files/18/2026-11/elenco-imprese-iscritte.pdf';
const repeated='https://prefettura.interno.gov.it/sites/default/files/0/2026-11/white-list-iscritti-13-novembre-2026.xlsx';
const newerReport={
  status:'unchanged',pending_urls:[],errors:[],
  document_observations:{[listedUrl]:{first_seen_at:'2026-11-14T08:00:00Z'},
    [applicantsUrl]:{first_seen_at:'2026-11-14T08:00:00Z'}},
  resources:{
    [listedUrl]:{role:'candidate',sha256:'new-listed',archived_sha256:'new-listed',source_keys:[],
      capture_history:[{sha256:'new-listed'},{sha256:'new-listed'}]},
    [applicantsUrl]:{role:'candidate',sha256:'new-applicants',archived_sha256:'new-applicants',source_keys:[]},
    [publishedUrl]:{role:'source',sha256:'published-catania-listed',source_keys:['catania-listed']},
    [undatedUrl]:{role:'candidate',sha256:'undated-revised'},
    [repeated]:{role:'candidate',sha256:'duplicate-discovery'}
  }
};
const gap=robotPublicationGap(newerReport,published);
assert.equal(gap.status,'ok');
assert.equal(gap.count,2); // Listed and applicants count as distinct documents.
assert.deepEqual(new Set(gap.later.map(r=>r.population)),new Set(['listed','applicant']));
assert.equal(gap.unclassified.length,2); // Undated file and discovered-only duplicate are not counted.
assert.equal(gap.incomplete,false);
const unrelated='https://prefettura.interno.gov.it/sites/default/files/18/2026-11/elenco-parcheggi-14-novembre-2026.pdf';
const withUnrelated={...newerReport,resources:{...newerReport.resources,
  [unrelated]:{role:'candidate',sha256:'parking-file',archived_sha256:'parking-file'}}};
assert.equal(robotPublicationGap(withUnrelated,published).count,2);
assert.equal(robotLastPublishedDate(published),'2026-11-06');
assert.equal(robotLastPublishedDate([]),'');
assert.equal(robotPublicationGap(null,published).status,'no_report');
assert.equal(robotPublicationGap(newerReport,[]).status,'no_release');
assert.equal(robotPublicationGap(newerReport,published).later.some(d=>d.url===publishedUrl),false);

// A unique source identity and reference date represent one candidate edition,
// even if the robot discovered several links with different byte identities.
const duplicates={...newerReport,resources:{...newerReport.resources,
  [repeated]:{...newerReport.resources[repeated],source_keys:['catania-listed']},
  [listedUrl]:{...newerReport.resources[listedUrl],source_keys:['catania-listed']}}};
assert.equal(robotPublicationGap(duplicates,published).count,2);

// Compare each population against its own published date, not the prefecture's maximum.
const uneven=[source('listed','listed','2026-11-13'),source('app','applicant','2026-11-06')];
const applicantBetween='https://prefettura.interno.gov.it/sites/default/files/18/2026-11/elenco-richiedenti-10-novembre-2026.pdf';
const applicantReport={status:'unchanged',resources:{[applicantBetween]:{role:'candidate',sha256:'candidate-new',archived_sha256:'candidate-new'}}};
assert.equal(robotPublicationGap(applicantReport,uneven).count,1);

// Ambiguous population/register mapping cannot make an older file appear newer.
const ambiguous='https://prefettura.interno.gov.it/sites/default/files/18/2026-11/elenco-white-list-10-novembre-2026.pdf';
const ambiguousReport={status:'unchanged',resources:{[ambiguous]:{role:'candidate',sha256:'ambiguous-new'}}};
assert.equal(robotPublicationGap(ambiguousReport,uneven).count,0);
assert.equal(robotPublicationGap(ambiguousReport,uneven).unclassified.length,1);

// Repeated captures of one immutable document must not inflate the count.
const repeatReport={status:'unchanged',resources:{[listedUrl]:{role:'candidate',sha256:'new-listed',archived_sha256:'new-listed',
  capture_history:[{sha256:'new-listed'},{sha256:'new-listed'},{sha256:'new-listed'}]}}};
assert.equal(robotPublicationGap(repeatReport,published).count,1);

// Same-day changed files need review; they cannot be counted as later editions.
const sameDay='https://prefettura.interno.gov.it/sites/default/files/18/2026-11/elenco-iscritti-06-novembre-2026.pdf';
assert.equal(robotPublicationGap({status:'unchanged',resources:{[sameDay]:{role:'source',sha256:'changed-same-day'}}},published).count,0);
assert.equal(robotPublicationGap({status:'unchanged',resources:{[sameDay]:{role:'source',sha256:'changed-same-day'}}},published).unclassified.length,1);

// Separate post-earthquake and ordinary registers remain distinct if source-bound.
const bologna=[
  source('prov-listed','listed','2026-08-14','published-prov','ordinary'),
  source('sisma-listed','listed','2026-08-14','published-sisma','post-sisma')
];
const provincial='https://prefettura.interno.gov.it/sites/default/files/0/2026-09/elenco-iscritti-provinciale-10-settembre-2026.pdf';
const sisma='https://prefettura.interno.gov.it/sites/default/files/0/2026-09/elenco-iscritti-post-sisma-10-settembre-2026.pdf';
const bolognaReport={status:'unchanged',resources:{
  [provincial]:{role:'source',sha256:'updated-prov',archived_sha256:'updated-prov',source_keys:['prov-listed']},
  [sisma]:{role:'source',sha256:'updated-sisma',archived_sha256:'updated-sisma',source_keys:['sisma-listed']}
}};
assert.equal(robotPublicationGap(bolognaReport,bologna).count,2);
assert.equal(robotPublicationGap({status:'unchanged',resources:{[listedUrl]:{role:'candidate',sha256:'discovered-only'}}},published).count,0);
assert.equal(robotPublicationGap({status:'unchanged',resources:{[listedUrl]:{role:'candidate',sha256:'discovered-only'}}},published).unclassified.length,1);
assert.equal(robotPublicationGap({...newerReport,status:'partial',pending_urls:[listedUrl]},published).incomplete,true);


// Queue order must never treat an unknown or absent baseline as a zero gap.
const {robotPriorityCompare}=require('../public-site/robots.js');
const prefectures=[{authority_key:'trento',name:'Trento'},
  {authority_key:'cosenza',name:'Cosenza'},
  {authority_key:'chieti',name:'Chieti'},
  {authority_key:'agrigento',name:'Agrigento'}];
const ranking=new Map([
  ['trento',{status:'ok',count:24,unclassified:[]}],
  ['chieti',{status:'ok',count:24,unclassified:[]}],
  ['cosenza',{status:'ok',count:2,unclassified:Array(201).fill(null)}],
  ['agrigento',{status:'no_release',count:null,unclassified:[]}],
]);
assert.deepEqual([...prefectures].sort((a,b)=>robotPriorityCompare(a,b,ranking,'gap')).map(x=>x.authority_key),
  ['chieti','trento','cosenza','agrigento']);
assert.deepEqual([...prefectures].sort((a,b)=>robotPriorityCompare(a,b,ranking,'unclassified')).map(x=>x.authority_key),
  ['cosenza','chieti','trento','agrigento']);
assert.equal([...prefectures].sort((a,b)=>robotPriorityCompare(a,b,ranking,'not_comparable'))[0].authority_key,'agrigento');
assert.deepEqual([...prefectures].sort((a,b)=>robotPriorityCompare(a,b,ranking,'name')).map(x=>x.authority_key),
  ['agrigento','chieti','cosenza','trento']);


// Applicant-language regression: a grammatical infinitive "to be enrolled"
// is not a currently enrolled business or a combined source.
const {robotDocumentPopulation}=require('../public-site/robots.js');
const udineApplicantName='elenco-dei-fornitori-che-hanno-chiesto-di-essere-iscritti_1.pdf';
assert.equal(robotDocumentPopulation(udineApplicantName),'applicant');
assert.equal(robotDocumentPopulation('fornitori_che_hanno_chiesto_di_essere_iscritti.pdf'),'applicant');
assert.equal(robotDocumentPopulation('elenco-ditte-iscritte-nelle-white-list_1.pdf'),'listed');
assert.equal(robotDocumentPopulation('elenco-iscritti-e-richiedenti-20-novembre-2026.pdf'),'listed_and_applicant');
const udineUrl='https://prefettura.interno.gov.it/sites/default/files/13/2026-11/'+udineApplicantName;
const udineUndatedReport={status:'unchanged',resources:{[udineUrl]:{
  role:'candidate',sha256:'udine-candidate',archived_sha256:'udine-candidate'}}};
const udineSelected=[
  source('udine-listed','listed','2026-09-09'),
  source('udine-applicants','applicant','2026-09-09')
];
const udineGap=robotPublicationGap(udineUndatedReport,udineSelected);
assert.equal(udineGap.count,0); // Filename has no official edition date.
assert.equal(udineGap.unclassified.length,1);
assert.equal(udineGap.unclassified[0].population,'applicant');

// Multiple URLs sharing a source/date group must not hide a distinct archived
// attachment or inflate binary versions for aliases of exactly the same bytes.
const listedVariant='https://prefettura.interno.gov.it/sites/default/files/18/2026-11/white-list-iscritti-13-novembre-2026-v2.xlsx';
const variantReport={status:'unchanged',resources:{
  [listedUrl]:{role:'candidate',sha256:'v1',archived_sha256:'v1'},
  [repeated]:{role:'candidate',sha256:'v1',archived_sha256:'v1'},
  [listedVariant]:{role:'candidate',sha256:'v2',archived_sha256:'v2'},
  [applicantsUrl]:{role:'candidate',sha256:'a1',archived_sha256:'a1'}
}};
const variantsGap=robotPublicationGap(variantReport,published);
assert.equal(variantsGap.count,2); // Preserve historical ranking unit.
assert.equal(variantsGap.laterLinkCount,4);
assert.equal(variantsGap.laterVariantCount,3);
assert.equal(variantsGap.laterAliasCount,1);
assert.equal(variantsGap.laterMultiVariantGroups,1);
assert.equal(variantsGap.later.find(r=>r.binding==='catania-listed').attachments.length,3);
assert.deepEqual(new Set(variantsGap.later.flatMap(r=>r.attachments.map(a=>a.url))),
  new Set([listedUrl,repeated,listedVariant,applicantsUrl]));
// Mixed/operational scopes may group separate listed/applicant documents by date.
// Keep both populations and byte identities; don't convert the group to a source edition.
const mixed=[source('operational','operational_mixed','2026-09-01')];
const mixedGap=robotPublicationGap({status:'partial',resources:{
  [listedUrl]:{role:'candidate',sha256:'listed-byte',archived_sha256:'listed-byte'},
  [applicantsUrl]:{role:'candidate',sha256:'app-byte',archived_sha256:'app-byte'}
}},mixed);
assert.equal(mixedGap.count,1);
assert.equal(mixedGap.laterVariantCount,2);
assert.equal(mixedGap.laterMultiVariantGroups,1);
assert.deepEqual(new Set(mixedGap.later[0].attachments.map(a=>a.population)),new Set(['listed','applicant']));
assert.equal(mixedGap.incomplete,true);
const emptyGap=robotPublicationGap({status:'unchanged',resources:{}},published);
assert.equal(emptyGap.laterVariantCount,0);
assert.equal(emptyGap.laterLinkCount,0);
assert.equal(emptyGap.laterAliasCount,0);
assert.equal(emptyGap.laterMultiVariantGroups,0);

console.log('Document history, publication baseline and candidate counts passed');


// Genova's exact rehashed 3 Dec pair is a finite discovery clue only.
// It must not turn a short-year filename or another authority into a general date rule.
{
  const {robotCandidateDocuments}=require('../public-site/robots.js');
  const listed='https://prefettura.interno.gov.it/sites/default/files/0/2026-12/wl-03-12-26.pdf';
  const applicant='https://prefettura.interno.gov.it/sites/default/files/0/2026-12/sez-richiedenti-03-12-26.pdf';
  const a='f0ec14e666044c35b5edcc6981bac215a0b333d4ee1a1a6e3b85594847a1c64d';
  const b='08017a8da23704f548fe52e68a9613c77ff69dcf6882a158f9333ece09fc3b11';
  const res=sha=>({role:'candidate',sha256:sha,archived_sha256:sha,source_keys:[]});
  const report={authority_key:'genova',status:'unchanged',resources:{[listed]:res(a),[applicant]:res(b)}};
  const baseline=[source('genova-listed','listed','2026-09-10'),source('genova-applicants','applicant','2026-09-10')];
  const result=robotPublicationGap(report,baseline);
  assert.equal(result.count,2);
  assert.equal(result.laterVariantCount,2);
  assert.equal(result.unclassified.length,0);
  assert.deepEqual(new Set(result.later.map(x=>x.binding)),new Set(['genova-listed','genova-applicants']));
  assert.ok(result.later.every(x=>x.date==='2026-12-03'));
  assert.equal(robotCandidateDocuments(report).length,2);
  assert.equal(robotDocumentHistory(report).length,2);
  assert.equal(robotDocumentDate(listed),'');
  assert.equal(robotDocumentDate(applicant),'');
  assert.equal(robotPublicationGap({...report,authority_key:'other'},baseline).count,0);
  for(const changed of [{...res(a),sha256:'replacement'},res('replacement'),{...res(a),source_keys:['genova-applicants']},{...res(a),archived_sha256:null}]){
    const altered={...report,resources:{[listed]:changed,[applicant]:res(b)}};
    assert.equal(robotPublicationGap(altered,baseline).count,1);
  }
  assert.equal(robotPublicationGap({...report,resources:{[listed+'?different=1']:res(a)}},baseline).count,0);
  assert.equal(robotPublicationGap(report,[{...baseline[0],sha256:a},{...baseline[1],sha256:b}]).count,0);
}

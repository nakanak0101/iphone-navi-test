// audit_facility_way_edge_presence is a diagnostic streaming crosswalk from
// PA/SA shared-node road Ways to emitted directed routing edges. It does not
// infer route selection, legal access, or physical passability.
package main

import (
	"compress/gzip"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"sort"
	"strconv"
)

type snapshot struct {
	SourcePBF string `json:"sourcePbf"`
	SourcePBFDate string `json:"sourcePbfDate"`
	Fresh *bool `json:"freshSourceBuild"`
}
type selectedAccess struct {
	Key string `json:"key"`
	Value string `json:"value"`
	Decision string `json:"currentHelperDecision"`
}
type roadInput struct {
	ID string `json:"roadWayId"`
	Highway string `json:"highway"`
	Service string `json:"serviceSubtype"`
	Oneway string `json:"onewayDirection"`
	Endpoints []string `json:"endpointNodeIds"`
	Access selectedAccess `json:"selectedAccess"`
	SharedNodes []string `json:"sharedNodeIds"`
	SharedCount int `json:"sharedNodeCount"`
	AtEndpoint bool `json:"sharedAtRoadEndpoint"`
}
type facilityInput struct {
	ID string `json:"facilityWayId"`
	Highway string `json:"highway"`
	Name string `json:"name"`
	RoadCount int `json:"sharedNodeRoadWayCount"`
	Truncated int `json:"truncatedRoadWaySamples"`
	Roads []roadInput `json:"sampledRoadWays"`
}
type auditInput struct {
	Scope string `json:"scope"`
	FeatureCounts map[string]int `json:"featureWaysByHighway"`
	FeatureCount int `json:"facilitySampleCount"`
	SampleLimit int `json:"sampleLimitPerFacility"`
	Facilities []facilityInput `json:"facilities"`
}
type buildInput struct {
	Region string `json:"region"`
	DirectedEdges int `json:"directedEdges"`
	Snapshot snapshot `json:"dataSnapshot"`
	Accounting struct {
		FacilityAudit auditInput `json:"regionalFacilityAdjacencyAudit"`
	} `json:"highwayClassAccounting"`
}
type edge struct {
	WayID string `json:"way_id"`
	From string `json:"from"`
	To string `json:"to"`
	Highway string `json:"highway"`
	Speed float64 `json:"speed"`
}
type pair struct {
	FacilityID string `json:"facilityWayId"`
	FacilityHighway string `json:"facilityHighway"`
	FacilityName string `json:"facilityName"`
	RoadID string `json:"roadWayId"`
	RoadHighway string `json:"auditHighway"`
	Service string `json:"serviceSubtype"`
	Oneway string `json:"onewayDirection"`
	Endpoints []string `json:"endpointNodeIds"`
	SharedNodes []string `json:"sharedNodeIds"`
	SharedCount int `json:"sharedNodeCount"`
	AtEndpoint bool `json:"sharedAtRoadEndpoint"`
	AccessKey string `json:"accessKey"`
	AccessValue string `json:"accessValue"`
	AccessDecision string `json:"accessDecision"`
	Edges int `json:"directedEdges"`
	EdgeHighways map[string]int `json:"edgeHighways"`
	Speeds map[string]int `json:"speedCountsKmh"`
	SampleFrom string `json:"sampleFrom"`
	SampleTo string `json:"sampleTo"`
}
type classSummary struct {
	FeatureWaysInAudit int `json:"featureWaysInAudit"`
	FeatureWaysWithSharedRoads int `json:"featureWaysWithSharedRoads"`
	SharedRoadWayPairs int `json:"sharedRoadWayPairs"`
	Present int `json:"sharedRoadWaysPresentInRouting"`
	Absent int `json:"sharedRoadWaysAbsentFromRouting"`
	DirectedEdges int `json:"directedEdgeCount"`
}
type output struct {
	SchemaVersion int `json:"schemaVersion"`
	Region string `json:"region"`
	SourcePBF string `json:"sourcePbf"`
	SourcePBFDate string `json:"sourcePbfDate"`
	FreshSourceBuild bool `json:"freshSourceBuild"`
	Scope string `json:"scope"`
	RoutingDirectedEdgesExpected int `json:"routingDirectedEdgesExpected"`
	RoutingDirectedEdgesScanned int `json:"routingDirectedEdgesScanned"`
	FacilityFeatureWaysByHighway map[string]int `json:"facilityFeatureWaysByHighway"`
	FacilityFeatureWayCount int `json:"facilityFeatureWayCount"`
	SampleLimitPerFacility int `json:"sampleLimitPerFacility"`
	TruncatedFacilityCount int `json:"truncatedFacilityCount"`
	TruncatedRoadWaySamples int `json:"truncatedRoadWaySamples"`
	TruncatedRoadWaysByFacility map[string]int `json:"truncatedRoadWaysByFacility"`
	FacilitiesWithSharedRoads int `json:"facilitiesWithSharedRoads"`
	SharedRoadWayPairs int `json:"sharedRoadWayPairs"`
	MatchedPairs int `json:"matchedSharedRoadWayPairs"`
	AbsentPairs int `json:"absentSharedRoadWayPairs"`
	ByFacilityHighway map[string]*classSummary `json:"sharedRoadWayPairsByFacilityHighway"`
	ByRoadHighway map[string]int `json:"roadWaysByRoutingHighway"`
	ByAccessDecision map[string]int `json:"roadWaysByAccessDecision"`
	EndpointCounts map[string]int `json:"sharedAtRoadEndpoint"`
	Matched []pair `json:"matchedRoadWayDetails"`
	Absent []pair `json:"absentRoadWayDetails"`
	Interpretation string `json:"interpretation"`
}
func speedKey(v float64) string { return strconv.FormatFloat(v, 'f', -1, 64) }
func skipValue(d *json.Decoder) error {
	t, err := d.Token()
	if err != nil { return err }
	delim, ok := t.(json.Delim)
	if !ok { return nil }
	switch delim {
	case '{':
		for d.More() {
			if _, err = d.Token(); err != nil { return err }
			if err = skipValue(d); err != nil { return err }
		}
		_, err = d.Token()
	case '[':
		for d.More() { if err = skipValue(d); err != nil { return err } }
		_, err = d.Token()
	}
	return err
}
func readBuild(r io.Reader) (buildInput, error) {
	var b buildInput
	if err := json.NewDecoder(r).Decode(&b); err != nil { return b, err }
	if b.Snapshot.Fresh == nil || !*b.Snapshot.Fresh {
		return b, errors.New("build report must explicitly declare freshSourceBuild=true")
	}
	if b.Snapshot.SourcePBF != "kanto-261217.osm.pbf" || b.Snapshot.SourcePBFDate != "2026-12-17" {
		return b, fmt.Errorf("unexpected PBF provenance %s %s", b.Snapshot.SourcePBF, b.Snapshot.SourcePBFDate)
	}
	a := b.Accounting.FacilityAudit
	if a.Scope != "regional_bbox_retained_ways_only" { return b, fmt.Errorf("unexpected facility audit scope %q", a.Scope) }
	if a.SampleLimit < 1 || a.FeatureCount != len(a.Facilities) || len(a.Facilities) == 0 {
		return b, errors.New("invalid facility feature count or sample limit")
	}
	return b, nil
}
func buildPairs(a auditInput) (map[string]*pair, map[string]*classSummary, int, int, error) {
	index := make(map[string]*pair)
	summaries := make(map[string]*classSummary)
	facilitiesWithRoads, totalPairs := 0, 0
	for _, f := range a.Facilities {
		if f.ID == "" || f.RoadCount != len(f.Roads)+f.Truncated || f.Truncated < 0 || len(f.Roads) > a.SampleLimit {
			return nil, nil, 0, 0, fmt.Errorf("invalid sample/count data for facility %s", f.ID)
		}
		s := summaries[f.Highway]
		if s == nil { s = &classSummary{}; summaries[f.Highway] = s }
		s.FeatureWaysInAudit++
		if f.RoadCount > 0 { s.FeatureWaysWithSharedRoads++; facilitiesWithRoads++ }
		s.SharedRoadWayPairs += f.RoadCount
		totalPairs += f.RoadCount
		for _, r := range f.Roads {
			if r.ID == "" { return nil, nil, 0, 0, errors.New("empty roadWayId") }
			key := f.ID + "/" + r.ID
			if _, exists := index[key]; exists { return nil, nil, 0, 0, fmt.Errorf("duplicate facility/road way pair %s", key) }
			index[key] = &pair{FacilityID:f.ID, FacilityHighway:f.Highway, FacilityName:f.Name, RoadID:r.ID,
				RoadHighway:r.Highway, Service:r.Service, Oneway:r.Oneway, Endpoints:r.Endpoints,
				SharedNodes:r.SharedNodes, SharedCount:r.SharedCount, AtEndpoint:r.AtEndpoint,
				AccessKey:r.Access.Key, AccessValue:r.Access.Value, AccessDecision:r.Access.Decision,
				EdgeHighways:map[string]int{}, Speeds:map[string]int{}}
		}
	}
	return index, summaries, facilitiesWithRoads, totalPairs, nil
}
func scanEdges(r io.Reader, index map[string]*pair) (int, error) {
	gz, err := gzip.NewReader(r)
	if err != nil { return 0, fmt.Errorf("open routing gzip: %w", err) }
	defer gz.Close()
	byWay := make(map[string][]*pair, len(index))
	for _, p := range index { byWay[p.RoadID] = append(byWay[p.RoadID], p) }
	d := json.NewDecoder(gz)
	root, err := d.Token()
	if err != nil { return 0, err }
	if root != json.Delim('{') { return 0, errors.New("routing JSON root must be object") }
	total, found := 0, false
	for d.More() {
		t, err := d.Token()
		if err != nil { return total, err }
		key, ok := t.(string)
		if !ok { return total, errors.New("routing root key must be string") }
		if key != "edges" { if err := skipValue(d); err != nil { return total, err }; continue }
		if found { return total, errors.New("duplicate edges key") }
		found = true
		t, err = d.Token()
		if err != nil || t != json.Delim('[') { return total, errors.New("routing edges must be array") }
		for d.More() {
			var e edge
			if err := d.Decode(&e); err != nil { return total, fmt.Errorf("decode edge %d: %w", total, err) }
			total++
			for _, p := range byWay[e.WayID] {
				p.Edges++
				p.EdgeHighways[e.Highway]++
				p.Speeds[speedKey(e.Speed)]++
				if p.SampleFrom == "" { p.SampleFrom, p.SampleTo = e.From, e.To }
			}
		}
		if _, err := d.Token(); err != nil { return total, err }
	}
	if _, err := d.Token(); err != nil { return total, err }
	if !found { return total, errors.New("routing JSON has no edges array") }
	if _, err := d.Token(); err != io.EOF { return total, errors.New("trailing JSON after routing root") }
	return total, nil
}
func run(b buildInput, scanned int, index map[string]*pair, sums map[string]*classSummary, facilitiesWithRoads, totalPairs int) (output, error) {
	if scanned != b.DirectedEdges { return output{}, fmt.Errorf("directed edge count mismatch: build report=%d scanned=%d", b.DirectedEdges, scanned) }
	a := b.Accounting.FacilityAudit
	o := output{SchemaVersion:1, Region:b.Region, SourcePBF:b.Snapshot.SourcePBF, SourcePBFDate:b.Snapshot.SourcePBFDate,
		FreshSourceBuild:true, Scope:a.Scope, RoutingDirectedEdgesExpected:b.DirectedEdges, RoutingDirectedEdgesScanned:scanned,
		FacilityFeatureWaysByHighway:a.FeatureCounts, FacilityFeatureWayCount:a.FeatureCount, SampleLimitPerFacility:a.SampleLimit,
		TruncatedRoadWaysByFacility:map[string]int{}, FacilitiesWithSharedRoads:facilitiesWithRoads, SharedRoadWayPairs:totalPairs,
		ByFacilityHighway:sums, ByRoadHighway:map[string]int{}, ByAccessDecision:map[string]int{}, EndpointCounts:map[string]int{},
		Matched:[]pair{}, Absent:[]pair{},
		Interpretation:"Crosswalk of source-audit topology links to emitted directed routing edges. Edge existence is not route selection or proof of legal/physical access."}
	for _, f := range a.Facilities {
		if f.Truncated > 0 { o.TruncatedFacilityCount++; o.TruncatedRoadWaySamples += f.Truncated; o.TruncatedRoadWaysByFacility[f.ID] = f.Truncated }
	}
	for _, p := range index {
		s := sums[p.FacilityHighway]
		if p.Edges > 0 {
			o.MatchedPairs++; s.Present++; s.DirectedEdges += p.Edges
			o.ByRoadHighway[p.RoadHighway]++; o.ByAccessDecision[p.AccessDecision]++
			if p.AtEndpoint { o.EndpointCounts["endpoint"]++ } else { o.EndpointCounts["interior"]++ }
			o.Matched = append(o.Matched, *p)
		} else { o.AbsentPairs++; s.Absent++; o.Absent = append(o.Absent, *p) }
	}
	sort.Slice(o.Matched, func(i,j int) bool { if o.Matched[i].FacilityID != o.Matched[j].FacilityID { return o.Matched[i].FacilityID < o.Matched[j].FacilityID }; return o.Matched[i].RoadID < o.Matched[j].RoadID })
	sort.Slice(o.Absent, func(i,j int) bool { if o.Absent[i].FacilityID != o.Absent[j].FacilityID { return o.Absent[i].FacilityID < o.Absent[j].FacilityID }; return o.Absent[i].RoadID < o.Absent[j].RoadID })
	return o, nil
}
func main() {
	reportPath := flag.String("build-report", "", "path to build-report.json")
	outPath := flag.String("out", "", "output JSON path (default stdout)")
	flag.Parse()
	if *reportPath == "" || flag.NArg() != 1 { flag.Usage(); os.Exit(2) }
	bf, err := os.Open(*reportPath); must(err); defer bf.Close()
	rf, err := os.Open(flag.Arg(0)); must(err); defer rf.Close()
	b, err := readBuild(bf); must(err)
	index, sums, fac, pairs, err := buildPairs(b.Accounting.FacilityAudit); must(err)
	scanned, err := scanEdges(rf, index); must(err)
	result, err := run(b, scanned, index, sums, fac, pairs); must(err)
	var w io.Writer = os.Stdout
	if *outPath != "" { f, err := os.Create(*outPath); must(err); defer f.Close(); w = f }
	enc := json.NewEncoder(w); enc.SetIndent("", "  "); must(enc.Encode(result))
}
func must(err error) { if err != nil { fmt.Fprintln(os.Stderr, err); os.Exit(1) } }

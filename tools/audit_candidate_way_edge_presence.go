// audit_candidate_way_edge_presence performs a streaming way_id crosswalk between
// a Chiba build-report.json and its emitted routing JSON.gz. It is diagnostic only.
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

type DataSnapshot struct {
	Mode             string `json:"mode"`
	SourcePBF        string `json:"sourcePbf"`
	SourcePBFDate    string `json:"sourcePbfDate"`
	FreshSourceBuild *bool  `json:"freshSourceBuild"`
}

type Candidate struct {
	WayID          string         `json:"wayId"`
	Highway        string         `json:"highway"`
	ReasonCodes    []string       `json:"reasonCodes"`
	Tags           map[string]any `json:"tagSnapshot"`
	ClosedWay      string         `json:"closedWay"`
	ValidNodeCount int            `json:"validNodeCount"`
	EndpointNodeIDs []string      `json:"endpointNodeIds"`
	BBoxLonLat     []float64      `json:"bboxLonLat"`
}

type CandidateAudit struct {
	Scope                          string                 `json:"scope"`
	SelectionRulesVersion          string                 `json:"selectionRulesVersion"`
	SampleLimitPerHighway          int                    `json:"sampleLimitPerHighway"`
	CandidateWaysByHighway         map[string]int         `json:"candidateWaysByHighway"`
	TruncatedSampleCountsByHighway map[string]int         `json:"truncatedSampleCountsByHighway"`
	SampledWaysByHighway           map[string][]Candidate `json:"sampledWaysByHighway"`
}

type BuildReport struct {
	Region        string       `json:"region"`
	DirectedEdges int          `json:"directedEdges"`
	DataSnapshot  DataSnapshot `json:"dataSnapshot"`
	HighwayClassAccounting struct {
		RegionalWayCandidateAudit CandidateAudit `json:"regionalWayCandidateAudit"`
	} `json:"highwayClassAccounting"`
}

type Edge struct {
	WayID   string  `json:"way_id"`
	From    string  `json:"from"`
	To      string  `json:"to"`
	Highway string  `json:"highway"`
	Speed   float64 `json:"speed"`
}

type ClassSummary struct {
	CandidateWaysInAudit          int `json:"candidateWaysInAudit"`
	CandidateSampleWays           int `json:"candidateSampleWays"`
	PresentInRoutingEdges         int `json:"presentInRoutingEdges"`
	AbsentFromRoutingEdges        int `json:"absentFromRoutingEdges"`
	DirectedEdgeCount             int `json:"directedEdgeCount"`
	WaysWithMultipleDirectedEdges int `json:"waysWithMultipleDirectedEdges"`
}

type WayDetail struct {
	WayID           string         `json:"wayId"`
	AuditHighway    string         `json:"auditHighway"`
	ReasonCodes     []string       `json:"reasonCodes"`
	Tags            map[string]any `json:"tags"`
	ClosedWay       string         `json:"closedWay"`
	ValidNodeCount  int            `json:"validNodeCount"`
	EndpointNodeIDs []string       `json:"endpointNodeIds"`
	BBoxLonLat      []float64      `json:"bboxLonLat"`
	DirectedEdges   int            `json:"directedEdges"`
	EdgeHighways    map[string]int `json:"edgeHighways"`
	SpeedCountsKmh  map[string]int `json:"speedCountsKmh"`
	SampleFrom      string         `json:"sampleFrom"`
	SampleTo        string         `json:"sampleTo"`
}

type CrosswalkReport struct {
	SchemaVersion                  int                     `json:"schemaVersion"`
	Region                          string                  `json:"region"`
	SourcePBF                       string                  `json:"sourcePbf"`
	SourcePBFDate                   string                  `json:"sourcePbfDate"`
	FreshSourceBuild                bool                    `json:"freshSourceBuild"`
	SelectionRulesVersion           string                  `json:"selectionRulesVersion"`
	AuditScope                      string                  `json:"auditScope"`
	RoutingDirectedEdgesExpected    int                     `json:"routingDirectedEdgesExpected"`
	RoutingDirectedEdgesScanned     int                     `json:"routingDirectedEdgesScanned"`
	CandidateWaysInAuditTotal       int                     `json:"candidateWaysInAuditTotal"`
	CandidateSampleCount            int                     `json:"candidateSampleCount"`
	CandidateMatchedWayCount        int                     `json:"candidateMatchedWayCount"`
	CandidateAbsentWayCount         int                     `json:"candidateAbsentWayCount"`
	CandidateWaysByHighway          map[string]int           `json:"candidateWaysByHighway"`
	TruncatedSampleCountsByHighway  map[string]int           `json:"truncatedSampleCountsByHighway"`
	CrosswalkByAuditHighway         map[string]*ClassSummary `json:"crosswalkByAuditHighway"`
	AbsentCandidateWayIDsByHighway  map[string][]string      `json:"absentCandidateWayIdsByHighway"`
	MatchedCandidateWayDetails      []WayDetail              `json:"matchedCandidateWayDetails"`
	Interpretation                  string                   `json:"interpretation"`
}

type candidateState struct {
	candidate  Candidate
	edges      int
	highways   map[string]int
	speeds     map[string]int
	sampleFrom string
	sampleTo   string
}

func speedKey(speed float64) string {
	return strconv.FormatFloat(speed, 'f', -1, 64)
}

func skipValue(decoder *json.Decoder) error {
	token, err := decoder.Token()
	if err != nil {
		return err
	}
	delim, ok := token.(json.Delim)
	if !ok {
		return nil
	}
	switch delim {
	case '{':
		for decoder.More() {
			if _, err := decoder.Token(); err != nil {
				return err
			}
			if err := skipValue(decoder); err != nil {
				return err
			}
		}
		_, err := decoder.Token()
		return err
	case '[':
		for decoder.More() {
			if err := skipValue(decoder); err != nil {
				return err
			}
		}
		_, err := decoder.Token()
		return err
	default:
		return nil
	}
}

func readBuildReport(reader io.Reader) (BuildReport, error) {
	var report BuildReport
	if err := json.NewDecoder(reader).Decode(&report); err != nil {
		return report, fmt.Errorf("decode build report: %w", err)
	}
	if report.DataSnapshot.FreshSourceBuild == nil {
		return report, errors.New("build report must explicitly declare dataSnapshot.freshSourceBuild")
	}
	audit := report.HighwayClassAccounting.RegionalWayCandidateAudit
	if audit.Scope != "regional_bbox_retained_ways_only" {
		return report, fmt.Errorf("unexpected way-candidate audit scope %q", audit.Scope)
	}
	if len(audit.SampledWaysByHighway) == 0 {
		return report, errors.New("build report has no sampledWaysByHighway")
	}
	return report, nil
}

func buildCandidateIndex(audit CandidateAudit) (map[string]*candidateState, map[string]*ClassSummary, int, error) {
	candidates := make(map[string]*candidateState)
	summaries := make(map[string]*ClassSummary)
	candidateTotal := 0
	for class, count := range audit.CandidateWaysByHighway {
		if count < 0 {
			return nil, nil, 0, fmt.Errorf("negative candidate count for %s", class)
		}
		summaries[class] = &ClassSummary{CandidateWaysInAudit: count}
		candidateTotal += count
	}
	for class, ways := range audit.SampledWaysByHighway {
		if summaries[class] == nil {
			summaries[class] = &ClassSummary{}
		}
		summaries[class].CandidateSampleWays = len(ways)
		for _, way := range ways {
			if way.WayID == "" {
				return nil, nil, 0, fmt.Errorf("empty wayId in sampled highway=%s", class)
			}
			if way.Highway != "" && way.Highway != class {
				return nil, nil, 0, fmt.Errorf("way %s class mismatch: bucket=%s value=%s", way.WayID, class, way.Highway)
			}
			if _, exists := candidates[way.WayID]; exists {
				return nil, nil, 0, fmt.Errorf("duplicate sampled OSM way ID %s", way.WayID)
			}
			if way.Highway == "" {
				way.Highway = class
			}
			candidates[way.WayID] = &candidateState{
				candidate: way,
				highways: make(map[string]int),
				speeds: make(map[string]int),
			}
		}
	}
	for class, count := range audit.TruncatedSampleCountsByHighway {
		if count < 0 {
			return nil, nil, 0, fmt.Errorf("negative truncated sample count for %s", class)
		}
		if summaries[class] == nil {
			summaries[class] = &ClassSummary{}
		}
	}
	return candidates, summaries, candidateTotal, nil
}

func scanRoutingEdges(reader io.Reader, candidates map[string]*candidateState) (int, error) {
	gzipReader, err := gzip.NewReader(reader)
	if err != nil {
		return 0, fmt.Errorf("open routing gzip: %w", err)
	}
	defer gzipReader.Close()
	decoder := json.NewDecoder(gzipReader)
	root, err := decoder.Token()
	if err != nil {
		return 0, fmt.Errorf("read routing JSON root: %w", err)
	}
	if root != json.Delim('{') {
		return 0, errors.New("routing JSON root must be an object")
	}
	totalEdges := 0
	foundEdges := false
	for decoder.More() {
		token, err := decoder.Token()
		if err != nil {
			return totalEdges, err
		}
		key, ok := token.(string)
		if !ok {
			return totalEdges, errors.New("routing JSON root has a non-string key")
		}
		if key != "edges" {
			if err := skipValue(decoder); err != nil {
				return totalEdges, fmt.Errorf("skip routing field %s: %w", key, err)
			}
			continue
		}
		if foundEdges {
			return totalEdges, errors.New("routing JSON has duplicate edges keys")
		}
		foundEdges = true
		arrayToken, err := decoder.Token()
		if err != nil {
			return totalEdges, err
		}
		if arrayToken != json.Delim('[') {
			return totalEdges, errors.New("routing edges field must be an array")
		}
		for decoder.More() {
			var edge Edge
			if err := decoder.Decode(&edge); err != nil {
				return totalEdges, fmt.Errorf("decode directed edge %d: %w", totalEdges, err)
			}
			totalEdges++
			if state := candidates[edge.WayID]; state != nil {
				state.edges++
				state.highways[edge.Highway]++
				state.speeds[speedKey(edge.Speed)]++
				if state.sampleFrom == "" {
					state.sampleFrom, state.sampleTo = edge.From, edge.To
				}
			}
		}
		if _, err := decoder.Token(); err != nil {
			return totalEdges, err
		}
	}
	if _, err := decoder.Token(); err != nil {
		return totalEdges, fmt.Errorf("close routing JSON root: %w", err)
	}
	if !foundEdges {
		return totalEdges, errors.New("routing JSON has no edges array")
	}
	if _, err := decoder.Token(); err != io.EOF {
		if err == nil {
			return totalEdges, errors.New("unexpected trailing JSON token")
		}
		return totalEdges, fmt.Errorf("finish routing JSON: %w", err)
	}
	return totalEdges, nil
}

func RunCrosswalk(buildReportReader, routingGzipReader io.Reader) (CrosswalkReport, error) {
	build, err := readBuildReport(buildReportReader)
	if err != nil {
		return CrosswalkReport{}, err
	}
	audit := build.HighwayClassAccounting.RegionalWayCandidateAudit
	candidates, summaries, candidateTotal, err := buildCandidateIndex(audit)
	if err != nil {
		return CrosswalkReport{}, err
	}
	totalEdges, err := scanRoutingEdges(routingGzipReader, candidates)
	if err != nil {
		return CrosswalkReport{}, err
	}
	if build.DirectedEdges > 0 && build.DirectedEdges != totalEdges {
		return CrosswalkReport{}, fmt.Errorf("routing edge count mismatch: build report=%d scanned=%d", build.DirectedEdges, totalEdges)
	}
	out := CrosswalkReport{
		SchemaVersion: 1,
		Region: build.Region,
		SourcePBF: build.DataSnapshot.SourcePBF,
		SourcePBFDate: build.DataSnapshot.SourcePBFDate,
		FreshSourceBuild: *build.DataSnapshot.FreshSourceBuild,
		SelectionRulesVersion: audit.SelectionRulesVersion,
		AuditScope: audit.Scope,
		RoutingDirectedEdgesExpected: build.DirectedEdges,
		RoutingDirectedEdgesScanned: totalEdges,
		CandidateWaysInAuditTotal: candidateTotal,
		CandidateSampleCount: len(candidates),
		CandidateWaysByHighway: audit.CandidateWaysByHighway,
		TruncatedSampleCountsByHighway: audit.TruncatedSampleCountsByHighway,
		CrosswalkByAuditHighway: summaries,
		AbsentCandidateWayIDsByHighway: make(map[string][]string),
		MatchedCandidateWayDetails: make([]WayDetail, 0),
		Interpretation: "Presence in emitted routing edges only; not selected-route evidence or proof of legal/physical access. Candidate samples may be truncated per highway class.",
	}
	for class, ways := range audit.SampledWaysByHighway {
		for _, way := range ways {
			state := candidates[way.WayID]
			summary := summaries[class]
			if state.edges == 0 {
				summary.AbsentFromRoutingEdges++
				out.CandidateAbsentWayCount++
				out.AbsentCandidateWayIDsByHighway[class] = append(out.AbsentCandidateWayIDsByHighway[class], way.WayID)
				continue
			}
			summary.PresentInRoutingEdges++
			summary.DirectedEdgeCount += state.edges
			if state.edges > 1 {
				summary.WaysWithMultipleDirectedEdges++
			}
			out.CandidateMatchedWayCount++
			out.MatchedCandidateWayDetails = append(out.MatchedCandidateWayDetails, WayDetail{
				WayID: way.WayID,
				AuditHighway: class,
				ReasonCodes: way.ReasonCodes,
				Tags: way.Tags,
				ClosedWay: way.ClosedWay,
				ValidNodeCount: way.ValidNodeCount,
				EndpointNodeIDs: way.EndpointNodeIDs,
				BBoxLonLat: way.BBoxLonLat,
				DirectedEdges: state.edges,
				EdgeHighways: state.highways,
				SpeedCountsKmh: state.speeds,
				SampleFrom: state.sampleFrom,
				SampleTo: state.sampleTo,
			})
		}
	}
	for class := range out.AbsentCandidateWayIDsByHighway {
		sort.Strings(out.AbsentCandidateWayIDsByHighway[class])
	}
	sort.Slice(out.MatchedCandidateWayDetails, func(i, j int) bool {
		return out.MatchedCandidateWayDetails[i].WayID < out.MatchedCandidateWayDetails[j].WayID
	})
	return out, nil
}

func main() {
	buildPath := flag.String("build-report", "", "path to Chiba build-report.json")
	routingPath := flag.String("routing", "", "path to chiba-routing.json.gz")
	outputPath := flag.String("out", "", "output JSON path (defaults to stdout)")
	flag.Parse()
	if *buildPath == "" || *routingPath == "" {
		flag.Usage()
		os.Exit(2)
	}
	buildFile, err := os.Open(*buildPath)
	must(err)
	defer buildFile.Close()
	routingFile, err := os.Open(*routingPath)
	must(err)
	defer routingFile.Close()
	report, err := RunCrosswalk(buildFile, routingFile)
	must(err)
	var writer io.Writer = os.Stdout
	if *outputPath != "" {
		outputFile, err := os.Create(*outputPath)
		must(err)
		defer outputFile.Close()
		writer = outputFile
	}
	encoder := json.NewEncoder(writer)
	encoder.SetIndent("", "  ")
	must(encoder.Encode(report))
}

func must(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

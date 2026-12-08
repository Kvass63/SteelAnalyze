using SteelAnalyze.Dtos;
using SteelAnalyze.Models;

namespace SteelAnalyze.Soap
{
    public class DefectClassData
    {
        public int Id { get; set; }
        public string Code { get; set; } = string.Empty;
        public string Name { get; set; } = string.Empty;
        public string Description { get; set; } = string.Empty;
        public int SeverityLevel { get; set; }
        public bool IsCritical { get; set; }

        public static DefectClassData From(DefectClass c) => new()
        {
            Id = c.Id,
            Code = c.Code,
            Name = c.Name,
            Description = c.Description,
            SeverityLevel = c.SeverityLevel,
            IsCritical = c.IsCritical()
        };
    }

    public class InspectionData
    {
        public int Id { get; set; }
        public string FileName { get; set; } = string.Empty;
        public DateTime InspectedAt { get; set; }
        public string Operator { get; set; } = string.Empty;
        public string DefectCode { get; set; } = string.Empty;
        public string DefectName { get; set; } = string.Empty;
        public int SeverityLevel { get; set; }
        public double Similarity { get; set; }
        public int NeighborVotes { get; set; }
        public SimilarityZone Zone { get; set; }
        public Verdict Verdict { get; set; }
        public Verdict? FinalVerdict { get; set; }
        public bool AwaitsReview { get; set; }

        public static InspectionData From(InspectionDto i) => new()
        {
            Id = i.Id,
            FileName = i.OriginalFileName,
            InspectedAt = i.InspectedAt,
            Operator = i.Operator,
            DefectCode = i.PredictedClassCode,
            DefectName = i.PredictedClassName,
            SeverityLevel = i.SeverityLevel,
            Similarity = i.Similarity,
            NeighborVotes = i.NeighborVotes,
            Zone = i.Zone,
            Verdict = i.Verdict,
            FinalVerdict = i.FinalVerdict,
            AwaitsReview = i.AwaitsReview
        };
    }

    public class DefectCountData
    {
        public string Code { get; set; } = string.Empty;
        public string Name { get; set; } = string.Empty;
        public int Count { get; set; }
        public double Share { get; set; }

        public static DefectCountData From(DefectsByClassRow row) => new()
        {
            Code = row.Code,
            Name = row.Name,
            Count = row.Count,
            Share = row.Share
        };
    }

    public class QualityReportData
    {
        public DateTime From { get; set; }
        public DateTime To { get; set; }
        public int Total { get; set; }
        public int Rejected { get; set; }
        public int AcceptedWithRemark { get; set; }
        public int AwaitingReview { get; set; }
        public List<DefectCountData> Defects { get; set; } = new();
    }
}

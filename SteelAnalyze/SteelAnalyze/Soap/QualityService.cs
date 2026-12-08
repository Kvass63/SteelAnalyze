using System.ServiceModel;
using SteelAnalyze.Services;

namespace SteelAnalyze.Soap
{
    public class QualityService : IQualityService
    {
        private readonly InspectionService _inspections;
        private readonly DefectClassService _classes;
        private readonly AnalyticsService _analytics;

        public QualityService(InspectionService inspections, DefectClassService classes, AnalyticsService analytics)
        {
            _inspections = inspections;
            _classes = classes;
            _analytics = analytics;
        }

        public List<DefectClassData> GetDefectClasses() =>
            _classes.GetAll().Select(DefectClassData.From).ToList();

        public InspectionData GetInspection(int id)
        {
            var result = _inspections.GetById(id);
            if (result.Error != null) throw new FaultException(result.Error.Message);

            return InspectionData.From(result.Value!);
        }

        public List<InspectionData> GetInspections(DateTime from, DateTime to) =>
            _inspections.GetAll(from, to, null, null).Select(InspectionData.From).ToList();

        public QualityReportData GetQualityReport(DateTime from, DateTime to)
        {
            var days = _analytics.GetVerdictsByDay(from, to);
            var defects = _analytics.GetDefectsByClass(from, to);

            return new QualityReportData
            {
                From = from,
                To = to,
                Total = days.Sum(d => d.Total),
                Rejected = days.Sum(d => d.Rejected),
                AcceptedWithRemark = days.Sum(d => d.AcceptedWithRemark),
                AwaitingReview = days.Sum(d => d.AwaitingReview),
                Defects = defects.Select(DefectCountData.From).ToList()
            };
        }
    }
}

using System.ServiceModel;
using Microsoft.AspNetCore.Authorization;

namespace SteelAnalyze.Soap
{
    [ServiceContract(Namespace = "urn:steelanalyze:quality")]
    public interface IQualityService
    {
        [OperationContract, Authorize]
        List<DefectClassData> GetDefectClasses();

        [OperationContract, Authorize]
        InspectionData GetInspection(int id);

        [OperationContract, Authorize]
        List<InspectionData> GetInspections(DateTime from, DateTime to);

        [OperationContract, Authorize]
        QualityReportData GetQualityReport(DateTime from, DateTime to);
    }
}

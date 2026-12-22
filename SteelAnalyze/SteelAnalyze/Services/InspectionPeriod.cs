using SteelAnalyze.Models;

namespace SteelAnalyze.Services
{
    public static class InspectionPeriod
    {
        public static IQueryable<Inspection> InPeriod(this IQueryable<Inspection> query, DateTime? from, DateTime? to)
        {
            if (from != null) query = query.Where(i => i.InspectedAt >= from);
            if (to != null)
            {
                var end = to.Value.TimeOfDay == TimeSpan.Zero ? to.Value.AddDays(1) : to.Value;
                query = query.Where(i => i.InspectedAt < end);
            }
            return query;
        }
    }
}

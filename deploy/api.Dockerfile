FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src
COPY SteelAnalyze/SteelAnalyze/SteelAnalyze.csproj SteelAnalyze/SteelAnalyze/
RUN dotnet restore SteelAnalyze/SteelAnalyze/SteelAnalyze.csproj -r linux-x64
COPY SteelAnalyze/SteelAnalyze/ SteelAnalyze/SteelAnalyze/
COPY training/model.onnx training/model.onnx
RUN dotnet publish SteelAnalyze/SteelAnalyze/SteelAnalyze.csproj -c Release -r linux-x64 --self-contained false --no-restore -o /app

FROM mcr.microsoft.com/dotnet/aspnet:10.0
WORKDIR /app
COPY --from=build /app .
USER root
RUN mkdir -p /app/data && chown $APP_UID /app/data
USER $APP_UID
ENV Urls=http://+:8080 \
    ConnectionStrings__Default="Data Source=/app/data/steelanalyze.db" \
    Storage__Root=/app/data/storage
EXPOSE 8080
ENTRYPOINT ["dotnet", "SteelAnalyze.dll"]

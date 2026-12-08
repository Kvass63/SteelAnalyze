using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.EntityFrameworkCore;
using Microsoft.IdentityModel.Tokens;
using SoapCore;
using SoapCore.Extensibility;
using SteelAnalyze.Auth;
using SteelAnalyze.Data;
using SteelAnalyze.Services;
using SteelAnalyze.Soap;

var builder = WebApplication.CreateBuilder(args);
builder.Configuration.AddKeyPerFile("/run/secrets", optional: true);

var jwtSettings = builder.Configuration.GetSection("Jwt").Get<JwtSettings>()
    ?? throw new InvalidOperationException("Секция Jwt отсутствует в конфигурации");
builder.Services.Configure<JwtSettings>(builder.Configuration.GetSection("Jwt"));

builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
    .AddJwtBearer(options =>
    {
        options.TokenValidationParameters = new TokenValidationParameters
        {
            ValidateIssuer = true,
            ValidIssuer = jwtSettings.Issuer,
            ValidateAudience = true,
            ValidAudience = jwtSettings.Audience,
            ValidateLifetime = true,
            IssuerSigningKey = jwtSettings.GetSecurityKey(),
            ValidateIssuerSigningKey = true,
        };
    });
builder.Services.AddAuthorization();

builder.Services.AddControllers()
    .AddJsonOptions(options => options.JsonSerializerOptions.Converters.Add(new JsonStringEnumConverter(allowIntegerValues: false)));
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddOpenApi();

builder.Services.AddDbContext<ApplicationDbContext>(options =>
    options.UseSqlite(builder.Configuration.GetConnectionString("Default")));

builder.Services.AddSingleton<ImageStorage>();
var modelPath = Path.Combine(AppContext.BaseDirectory, builder.Configuration["Model:Path"] ?? "model.onnx");
if (File.Exists(modelPath))
    builder.Services.AddSingleton<IEmbeddingExtractor>(new OnnxEmbeddingExtractor(modelPath));
else
    builder.Services.AddSingleton<IEmbeddingExtractor, UnavailableEmbeddingExtractor>();

builder.Services.AddScoped<AuthService>();
builder.Services.AddSingleton<LoginEncryption>();
builder.Services.AddScoped<DefectClassService>();
builder.Services.AddScoped<ReferenceService>();
builder.Services.AddScoped<ReferenceImporter>();
builder.Services.AddScoped<InspectionService>();
builder.Services.AddScoped<RecognitionService>();
builder.Services.AddScoped<AnalyticsService>();

builder.Services.AddSoapCore();
builder.Services.AddScoped<QualityService>();
builder.Services.AddSoapMessageProcessor(new AuthorizeOperationMessageProcessor(
    new Dictionary<string, Type> { ["/soap/quality"] = typeof(QualityService) }));

var app = builder.Build();

using (var scope = app.Services.CreateScope())
{
    var db = scope.ServiceProvider.GetRequiredService<ApplicationDbContext>();
    db.Database.Migrate();
    try
    {
        DbSeeder.Seed(db);
    }
    catch (DbUpdateException)
    {
        app.Logger.LogInformation("Начальные данные уже добавлены другим экземпляром сервера");
    }

    var extractor = app.Services.GetRequiredService<IEmbeddingExtractor>();
    if (extractor.IsAvailable)
        app.Logger.LogInformation("Модель распознавания загружена: {Path} (версия {Version})", modelPath, extractor.ModelVersion);
    else
        app.Logger.LogWarning("Файл модели {Path} не найден: распознавание недоступно", modelPath);
    ReferenceEmbeddingUpdater.Update(db, extractor, app.Services.GetRequiredService<ImageStorage>(), app.Logger);
}

if (app.Environment.IsDevelopment())
{
    app.MapOpenApi();
}

if (!app.Environment.IsDevelopment())
{
    app.UseHttpsRedirection();
}
app.UseAuthentication();
app.UseAuthorization();
((IApplicationBuilder)app).UseSoapEndpoint<QualityService>("/soap/quality", new SoapEncoderOptions(), SoapSerializer.XmlSerializer);
app.MapControllers();

app.Run();
